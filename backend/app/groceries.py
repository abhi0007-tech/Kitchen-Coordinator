"""Household pantry observations and externally placed order lines."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth import current_user, require_household
from app.coverage import coverage_views
from app.database import get_db
from app.grocery_calculation import calculate_groceries, for_meal
from app.grocery_schemas import OrderInput, PantryInput
from app.ingredients import canonical
from app.models import ExternalOrderLine, Household, PantryBalance, User
from app.planning import calendar_view, current_time
from app.recipes import decimal_text
from app.schemas import Slot

router = APIRouter(prefix="/api/households/{household_id}", tags=["Pantry and groceries"])


def require_cook(household_id, user, db):
    membership = require_household(household_id, user, db)
    if membership.role != "cook":
        raise HTTPException(403, "Only the assigned cook can record pantry checks and external orders.")


def pantry_view(row):
    return {"id": row.id, "ingredient_key": row.ingredient_key, "unit": row.unit,
            "state": row.state, "quantity": None if row.quantity is None else decimal_text(row.quantity),
            "checked_at": row.checked_at}


def order_view(row):
    return {"id": row.id, "client_key": row.client_key, "ingredient_key": row.ingredient_key,
            "unit": row.unit, "outstanding_quantity": decimal_text(row.outstanding_quantity),
            "expected_arrival": row.expected_arrival, "status": row.status,
            "purchase_id": row.purchase_id, "ordered_quantity": decimal_text(row.ordered_quantity),
            "received_quantity": decimal_text(row.received_quantity), "cancelled_quantity": decimal_text(row.cancelled_quantity),
            "actual_cost": None if row.actual_cost is None else format(row.actual_cost, '.2f')}


def plan_window(household, start, end, now):
    start = start or now.astimezone(ZoneInfo(household.timezone)).date()
    end = end or (start + timedelta(days=1) if start < date.max else start)
    if end < start or (end - start).days > 30:
        raise HTTPException(422, "Choose a planning window of 1 to 31 days.")
    return start, end


def grocery_plan(db, household_id, start, end, focus=None):
    meals = calendar_view(db, household_id, start, end)
    pantry = [{"id": row.id, "ingredient_key": row.ingredient_key, "unit": row.unit, "state": row.state,
               "quantity": row.quantity, "checked_at": row.checked_at}
              for row in db.scalars(select(PantryBalance).where(PantryBalance.household_id == household_id))]
    orders = [{**order_view(row), "outstanding_quantity": row.outstanding_quantity}
              for row in db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.household_id == household_id).order_by(ExternalOrderLine.id))]
    coverages = coverage_views(db, household_id, meals, pantry)
    plan = calculate_groceries(meals, pantry, orders, coverages)
    notices = [{"meal_date": meal["meal_date"], "slot": meal["slot"], "status": meal["schedule_status"]}
               for meal in meals if not meal["skipped"] and not meal['completed_at'] and meal["portions"] > 0 and not meal["menu"]]
    result = {**plan, "start": start, "end": end, "timezone": db.get(Household, household_id).timezone,
              "notices": notices, "coverage_checks": coverages}
    if focus:
        result["meal"] = next(row for row in meals if (row["meal_date"], row["slot"]) == focus)
    return result


@router.get("/pantry")
def read_pantry(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    return [pantry_view(row) for row in db.scalars(select(PantryBalance).where(
        PantryBalance.household_id == household_id).order_by(PantryBalance.ingredient_key, PantryBalance.unit))]


@router.put("/pantry")
def check_pantry(household_id: int, data: PantryInput, now: datetime = Depends(current_time),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    row_id = write_pantry(db, household_id, data, user, now)
    db.commit()
    return pantry_view(db.get(PantryBalance, row_id))


def write_pantry(db, household_id, data, user, now):
    require_cook(household_id, user, db)
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    key, unit, quantity = canonical(data.ingredient, data.unit, data.quantity)
    values = {"state": data.state, "quantity": quantity}
    if data.state == "confirmed":
        values["checked_at"] = now
    statement = insert(PantryBalance).values(household_id=household_id, ingredient_key=key, unit=unit, **values)
    row_id = db.scalar(statement.on_conflict_do_update(
        constraint="uq_pantry_household_ingredient_unit", set_=values,
    ).returning(PantryBalance.id))
    return row_id


def order_values(data, household):
    key, unit, quantity = canonical(data.ingredient, data.unit, data.outstanding_quantity)
    arrival = data.expected_arrival
    # datetime-local values from the UI are explicitly household-local.
    if arrival is not None and arrival.tzinfo is None:
        arrival = arrival.replace(tzinfo=ZoneInfo(household.timezone))
    return {"ingredient_key": key, "unit": unit, "outstanding_quantity": quantity,
            "expected_arrival": arrival, "status": data.status}


@router.get("/orders")
def list_orders(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    return [order_view(row) for row in db.scalars(select(ExternalOrderLine).where(
        ExternalOrderLine.household_id == household_id).order_by(ExternalOrderLine.id))]


@router.post("/orders", status_code=201)
def record_order(household_id: int, data: OrderInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db)
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    values = order_values(data, db.get(Household, household_id))
    row = db.scalar(select(ExternalOrderLine).where(
        ExternalOrderLine.household_id == household_id, ExternalOrderLine.client_key == str(data.client_key)))
    if row is None:
        raise HTTPException(409, 'Use purchase proposals to record new orders with actual costs and spending approval.')
    if any(getattr(row, key) != value for key, value in values.items()):
        raise HTTPException(409, "This order line is already recorded. Edit it to correct the quantity or ETA.")
    db.commit()
    return order_view(row)


@router.put("/orders/{order_id}")
def correct_order(household_id: int, order_id: int, data: OrderInput,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db)
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    row = db.scalar(select(ExternalOrderLine).where(
        ExternalOrderLine.household_id == household_id, ExternalOrderLine.id == order_id).with_for_update())
    if row is None:
        raise HTTPException(404, "External order line not found.")
    values = order_values(data, db.get(Household, household_id))
    if row.purchase_id or row.received_quantity or row.cancelled_quantity:
        if values['ingredient_key'] != row.ingredient_key or values['unit'] != row.unit or values['outstanding_quantity'] != row.outstanding_quantity or values['status'] != row.status:
            raise HTTPException(409, 'Use delivery confirmation to receive or cancel purchased/received quantities. Only the ETA can be corrected here.')
    else:
        row.ordered_quantity = values['outstanding_quantity']
        if values['status'] == 'cancelled':
            row.cancelled_quantity = values['outstanding_quantity']
            values['outstanding_quantity'] = 0
    for key, value in values.items():
        setattr(row, key, value)
    db.commit()
    return order_view(row)


@router.get("/groceries")
def combined_groceries(household_id: int, start: date | None = None, end: date | None = None,
                       now: datetime = Depends(current_time), user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    start, end = plan_window(db.get(Household, household_id), start, end, now)
    return grocery_plan(db, household_id, start, end)


@router.get("/meals/{meal_date}/{slot}/ingredients")
def meal_ingredients(household_id: int, meal_date: date, slot: Slot,
                     start: date | None = None, end: date | None = None,
                     now: datetime = Depends(current_time), user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    start, end = plan_window(db.get(Household, household_id), start or meal_date, end, now)
    if not start <= meal_date <= end:
        raise HTTPException(422, "Include this meal in the shared planning window.")
    plan = grocery_plan(db, household_id, start, end, focus=(meal_date, slot))
    return {**plan, "items": for_meal(plan, meal_date, slot)}
