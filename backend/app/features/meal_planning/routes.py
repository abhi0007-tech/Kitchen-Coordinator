"""Household food rules, meal calendar and daily schedule endpoints."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_household
from app.core.clock import current_time
from app.core.schemas import Slot
from app.db.session import get_db
from app.features.households.models import Household, User
from app.features.meal_planning.models import FoodRule
from app.features.meal_planning.schemas import MealInput, RuleInput, DishRequestInput, RequestSeenInput
from app.features.meal_planning.notifications import request_inbox, mark_request_seen
from app.features.meal_planning.service import calendar_view, find_rule, rule_view, write_meal, write_dish_request


router = APIRouter(prefix="/api/households/{household_id}", tags=["Household planning"])


@router.put('/meals/{meal_date}/{slot}/dish-request')
def save_dish_request(household_id: int, meal_date: date, slot: Slot, data: DishRequestInput,
                      user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(current_time)):
    write_dish_request(db, household_id, meal_date, slot, data, user, now)
    db.commit()
    return next(m for m in calendar_view(db, household_id, meal_date, meal_date) if m['slot'] == slot)


@router.get('/dish-requests')
def dish_request_notifications(household_id: int, start: date | None = None,
        now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return request_inbox(db, household_id, user, now, start)


@router.post('/meals/{meal_date}/{slot}/dish-request/seen')
def read_dish_request(household_id: int, meal_date: date, slot: Slot, data: RequestSeenInput,
        user: User = Depends(current_user), db: Session = Depends(get_db)):
    mark_request_seen(db, household_id, meal_date, slot, user, data)
    db.commit()
    return {'status': 'read'}


@router.get("/rules")
def list_rules(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='preferences.read')
    return [rule_view(rule) for rule in db.scalars(select(FoodRule).where(FoodRule.household_id == household_id).order_by(FoodRule.id))]


@router.post("/rules", status_code=201)
def create_rule(household_id: int, data: RuleInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='preferences.write')
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    rule = FoodRule(household_id=household_id, **data.model_dump())
    db.add(rule)
    db.commit()
    return rule_view(rule)


@router.put("/rules/{rule_id}")
def update_rule(household_id: int, rule_id: int, data: RuleInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='preferences.write')
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    rule = find_rule(db, household_id, rule_id)
    for key, value in data.model_dump().items():
        setattr(rule, key, value)
    db.commit()
    return rule_view(rule)


@router.delete("/rules/{rule_id}", status_code=204)
def remove_rule(household_id: int, rule_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='preferences.write')
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    db.delete(find_rule(db, household_id, rule_id))
    db.commit()


@router.get("/meals")
def list_meals(household_id: int, start: date, end: date,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='meals.read')
    if end < start or (end - start).days > 30:
        raise HTTPException(422, "Choose a date range of 1 to 31 days.")
    return calendar_view(db, household_id, start, end, lock_read=True)


@router.get("/meals/{meal_date}/{slot}")
def read_meal(household_id: int, meal_date: date, slot: Slot,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='meals.read')
    return next(meal for meal in calendar_view(db, household_id, meal_date, meal_date, lock_read=True) if meal["slot"] == slot)


@router.get("/schedule")
def today_tomorrow(household_id: int, start_date: date | None = None,
                   now: datetime = Depends(current_time), user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='schedule.read')
    household = db.get(Household, household_id)
    today = now.astimezone(ZoneInfo(household.timezone)).date()
    start = start_date or today
    if start == date.max:
        raise HTTPException(422, "Choose a start date before 9999-12-31.")
    end = start + timedelta(days=1)
    meals = calendar_view(db, household_id, start, end, lock_read=True)
    return {"timezone": household.timezone, "today": today, "is_preview": start != today,
            "days": [{"date": day,
                      "label": "Today" if day == today else "Tomorrow" if day == today + timedelta(days=1) else day.strftime("%A"),
                      "meals": [meal for meal in meals if meal["meal_date"] == day]}
                     for day in (start, end)]}


@router.put("/meals/{meal_date}/{slot}")
def save_meal(household_id: int, meal_date: date, slot: Slot, data: MealInput,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    write_meal(db, household_id, meal_date, slot, data, user)
    db.commit()
    return next(meal for meal in calendar_view(db, household_id, meal_date, meal_date) if meal["slot"] == slot)
