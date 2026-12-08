"""Shared grocery, meal-ingredient and external-order endpoints."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_cook, require_household
from app.core.clock import current_time
from app.core.revisions import check_revision
from app.core.schemas import Slot
from app.db.session import get_db
from app.features.groceries.calculation import for_meal
from app.features.groceries.models import ExternalOrderLine
from app.features.groceries.schemas import OrderInput
from app.features.groceries.service import grocery_plan, order_values, order_view, plan_window
from app.features.households.models import Household, User


router = APIRouter(prefix="/api/households/{household_id}", tags=["Pantry and groceries"])


@router.get("/orders")
def list_orders(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='orders.read')
    return [order_view(row) for row in db.scalars(select(ExternalOrderLine).where(
        ExternalOrderLine.household_id == household_id).order_by(ExternalOrderLine.id))]


@router.post("/orders", status_code=201)
def record_order(household_id: int, data: OrderInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db, action='orders.write')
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
    require_cook(household_id, user, db, action='orders.write')
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    row = db.scalar(select(ExternalOrderLine).where(
        ExternalOrderLine.household_id == household_id, ExternalOrderLine.id == order_id).with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, "External order line not found.")
    values = order_values(data, db.get(Household, household_id))
    if row.purchase_id or row.received_quantity or row.cancelled_quantity:
        if values['ingredient_key'] != row.ingredient_key or values['unit'] != row.unit or values['outstanding_quantity'] != row.outstanding_quantity or values['status'] != row.status:
            raise HTTPException(409, 'Use delivery confirmation to receive or cancel purchased/received quantities. Only the ETA can be corrected here.')
    check_revision(data.expected_version, order_view(row),
                   unchanged=all(getattr(row, key) == value for key, value in values.items()), label='Order')
    if not (row.purchase_id or row.received_quantity or row.cancelled_quantity):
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
    require_household(household_id, user, db, action='groceries.read')
    start, end = plan_window(db.get(Household, household_id), start, end, now)
    return grocery_plan(db, household_id, start, end)


@router.get("/meals/{meal_date}/{slot}/ingredients")
def meal_ingredients(household_id: int, meal_date: date, slot: Slot,
                     start: date | None = None, end: date | None = None,
                     now: datetime = Depends(current_time), user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='groceries.read')
    start, end = plan_window(db.get(Household, household_id), start or meal_date, end, now)
    if not start <= meal_date <= end:
        raise HTTPException(422, "Include this meal in the shared planning window.")
    plan = grocery_plan(db, household_id, start, end, focus=(meal_date, slot))
    return {**plan, "items": for_meal(plan, meal_date, slot)}
