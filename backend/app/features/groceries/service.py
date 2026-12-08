"""Shared ingredient plan, planning windows and incoming-order serialization."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.quantities import decimal_text
from app.core.revisions import digest
from app.features.groceries.calculation import calculate_groceries, project_items
from app.features.groceries.models import ExternalOrderLine
from app.features.households.models import Household
from app.features.meal_planning.service import calendar_view
from app.features.meal_planning.models import MealEntry
from app.features.recipes.models import MealRecipe
from app.features.pantry.coverage import coverage_views
from app.features.pantry.models import PantryBalance
from app.features.pantry.units import canonical


def order_view(row):
    result = {"id": row.id, "client_key": row.client_key, "ingredient_key": row.ingredient_key,
            "unit": row.unit, "outstanding_quantity": decimal_text(row.outstanding_quantity),
            "expected_arrival": row.expected_arrival, "status": row.status,
            "purchase_id": row.purchase_id, "ordered_quantity": decimal_text(row.ordered_quantity),
            "received_quantity": decimal_text(row.received_quantity), "cancelled_quantity": decimal_text(row.cancelled_quantity),
            "actual_cost": None if row.actual_cost is None else format(row.actual_cost, '.2f')}
    return {**result, 'version': digest(result)}


def plan_window(household, start, end, now):
    start = start or now.astimezone(ZoneInfo(household.timezone)).date()
    end = end or (start + timedelta(days=1) if start < date.max else start)
    if end < start or (end - start).days > 30:
        raise HTTPException(422, "Choose a planning window of 1 to 31 days.")
    return start, end


def grocery_plan(db, household_id, start, end, focus=None):
    # All writers lock this row first. Hold a shared lock throughout this
    # multi-query read so attendance, menus, stock and orders form one snapshot.
    db.scalar(select(Household).where(Household.id == household_id).with_for_update(read=True))
    earliest = db.scalar(select(func.min(MealEntry.meal_date)).join(MealRecipe, MealRecipe.meal_id == MealEntry.id).where(
        MealEntry.household_id == household_id, MealEntry.meal_date <= end,
        MealEntry.completed_at.is_(None), MealEntry.skipped.is_(False)))
    allocation_start = min(start, earliest) if earliest else start
    meals = calendar_view(db, household_id, start, end, include_earlier=True)
    pantry = [{"id": row.id, "ingredient_key": row.ingredient_key, "unit": row.unit, "state": row.state,
               "quantity": row.quantity, "checked_at": row.checked_at}
              for row in db.scalars(select(PantryBalance).where(PantryBalance.household_id == household_id))]
    orders = [{**order_view(row), "outstanding_quantity": row.outstanding_quantity}
              for row in db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.household_id == household_id).order_by(ExternalOrderLine.id))]
    coverages = coverage_views(db, household_id, meals, pantry)
    plan = calculate_groceries(meals, pantry, orders, coverages)
    if allocation_start < start:
        plan['items'] = project_items(plan, lambda row: start <= row['meal_date'] <= end)
    notices = [{"meal_date": meal["meal_date"], "slot": meal["slot"], "status": meal["schedule_status"]}
               for meal in meals if start <= meal['meal_date'] <= end and not meal["skipped"] and not meal['completed_at'] and meal["portions"] > 0 and not meal["menu"]]
    result = {**plan, "start": start, "end": end, "timezone": db.get(Household, household_id).timezone,
              "allocation_start": allocation_start,
              "notices": notices, "coverage_checks": [row for row in coverages if start <= row['meal_date'] <= end]}
    if focus:
        result["meal"] = next(row for row in meals if (row["meal_date"], row["slot"]) == focus)
    return result


def order_values(data, household):
    key, unit, quantity = canonical(data.ingredient, data.unit, data.outstanding_quantity)
    arrival = data.expected_arrival
    # datetime-local values from the UI are explicitly household-local.
    if arrival is not None and arrival.tzinfo is None:
        arrival = arrival.replace(tzinfo=ZoneInfo(household.timezone))
    return {"ingredient_key": key, "unit": unit, "outstanding_quantity": quantity,
            "expected_arrival": arrival, "status": data.status}
