"""The same meal serialization and portion calculation serve both roles."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth import current_user, require_household
from app.database import get_db
from app.models import Diner, FoodRule, Household, MealAbsence, MealEntry, MealRecipe, User
from app.schemas import MealInput, MenuInput, RuleInput, Slot
from app.menu import enrich_menu, menu_conflicts, schedule_one_cook
from app.recipes import recipe_collection

router = APIRouter(prefix="/api/households/{household_id}", tags=["Household planning"])
SLOTS = ("breakfast", "lunch", "dinner")


def rule_view(rule):
    return {key: getattr(rule, key) for key in (
        "id", "household_id", "description", "category", "strictness", "schedule",
        "weekdays", "applies_on", "meal_slots", "weekly_count",
        "required_tags",
    )}


def applies(rule, day, slot):
    return slot in rule.meal_slots and (
        rule.schedule == "always"
        or (rule.schedule == "weekdays" and day.weekday() in rule.weekdays)
        or (rule.schedule == "date" and day == rule.applies_on)
    )


def calculate_portions(usual_ids, absent_ids, guests, skipped):
    return 0 if skipped else len(set(usual_ids) - set(absent_ids)) + guests


def calendar_view(db, household_id, start, end):
    household = db.get(Household, household_id)
    recipes = {recipe["id"]: recipe for recipe in recipe_collection(db)}
    selections = db.execute(select(MealRecipe.meal_id, MealRecipe.recipe_id).join(
        MealEntry, MealEntry.id == MealRecipe.meal_id,
    ).where(MealRecipe.household_id == household_id).order_by(MealRecipe.meal_id, MealRecipe.position)).all()
    menus = {}
    for meal_id, recipe_id in selections:
        menus.setdefault(meal_id, []).append(recipes[recipe_id])
    diners = db.scalars(select(Diner).where(Diner.household_id == household_id).order_by(Diner.id)).all()
    rules = db.scalars(select(FoodRule).where(FoodRule.household_id == household_id).order_by(FoodRule.id)).all()
    # Read each entry and its absences in one statement so a concurrent save
    # cannot mix old guest counts with a new attendance list.
    rows = db.execute(select(MealEntry, MealAbsence.diner_id).outerjoin(
        MealAbsence, MealAbsence.meal_id == MealEntry.id,
    ).where(
        MealEntry.household_id == household_id,
    )).all()
    by_key = {}
    absent_by_meal = {}
    for entry, diner_id in rows:
        by_key[(entry.meal_date, entry.slot)] = entry
        if diner_id is not None:
            absent_by_meal.setdefault(entry.id, []).append(diner_id)
    result = []
    days = {start + timedelta(days=index) for index in range((end - start).days + 1)}
    days.update(entry.meal_date for entry in by_key.values() if entry.id in menus)
    for day in sorted(days):
        for slot in SLOTS:
            entry = by_key.get((day, slot))
            usual = [{"id": person.id, "name": person.name} for person in diners if slot in person.meal_slots]
            absent = sorted(absent_by_meal.get(entry.id, [])) if entry else []
            guests = entry.guest_count if entry else 0
            skipped = entry.skipped if entry else False
            meal = {
                "id": entry.id if entry else None, "household_id": household_id,
                "meal_date": day, "slot": slot, "usual_diners": usual,
                "absent_diner_ids": absent, "guest_count": guests, "skipped": skipped,
                "is_party": entry.is_party if entry else False,
                "serving_time": entry.serving_time if entry else None,
                "dietary_rule": entry.dietary_rule if entry else "",
                "dietary_tags": entry.dietary_tags if entry else [],
                "completed_at": entry.completed_at if entry else None,
                "portions": calculate_portions([p["id"] for p in usual], absent, guests, skipped),
                "applicable_rules": [rule_view(rule) for rule in rules if applies(rule, day, slot)],
            }
            meal.update(enrich_menu(meal, menus.get(entry.id, []) if entry else [], household.timezone))
            result.append(meal)
    schedule_one_cook(result)
    return [meal for meal in result if start <= meal["meal_date"] <= end]


@router.get("/rules")
def list_rules(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    return [rule_view(rule) for rule in db.scalars(select(FoodRule).where(FoodRule.household_id == household_id).order_by(FoodRule.id))]


@router.post("/rules", status_code=201)
def create_rule(household_id: int, data: RuleInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, edit=True)
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    rule = FoodRule(household_id=household_id, **data.model_dump())
    db.add(rule)
    db.commit()
    return rule_view(rule)


def find_rule(db, household_id, rule_id):
    rule = db.scalar(select(FoodRule).where(FoodRule.id == rule_id, FoodRule.household_id == household_id))
    if not rule:
        raise HTTPException(404, "Food preference not found.")
    return rule


@router.put("/rules/{rule_id}")
def update_rule(household_id: int, rule_id: int, data: RuleInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, edit=True)
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    rule = find_rule(db, household_id, rule_id)
    for key, value in data.model_dump().items():
        setattr(rule, key, value)
    db.commit()
    return rule_view(rule)


@router.delete("/rules/{rule_id}", status_code=204)
def remove_rule(household_id: int, rule_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, edit=True)
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    db.delete(find_rule(db, household_id, rule_id))
    db.commit()


@router.get("/meals")
def list_meals(household_id: int, start: date, end: date,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    if end < start or (end - start).days > 30:
        raise HTTPException(422, "Choose a date range of 1 to 31 days.")
    return calendar_view(db, household_id, start, end)


@router.get("/meals/{meal_date}/{slot}")
def read_meal(household_id: int, meal_date: date, slot: Slot,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    return next(meal for meal in calendar_view(db, household_id, meal_date, meal_date) if meal["slot"] == slot)


@router.get("/recipes")
def list_recipes(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    return recipe_collection(db)


@router.put("/meals/{meal_date}/{slot}/menu")
def save_menu(household_id: int, meal_date: date, slot: Slot, data: MenuInput,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    write_menu(db, household_id, meal_date, slot, data, user)
    db.commit()
    return next(item for item in calendar_view(db, household_id, meal_date, meal_date) if item["slot"] == slot)


def write_menu(db, household_id, meal_date, slot, data, user):
    membership = require_household(household_id, user, db)
    if membership.role != "cook":
        raise HTTPException(403, "Only the assigned cook can edit the menu.")
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    # Preserve attendance/time when a default meal gets its first menu. Both
    # menu writers and Phase 2 attendance upserts lock the same meal row.
    db.execute(insert(MealEntry).values(household_id=household_id, meal_date=meal_date, slot=slot)
               .on_conflict_do_nothing(constraint="uq_meal_household_date_slot"))
    entry = db.scalar(select(MealEntry).where(
        MealEntry.household_id == household_id, MealEntry.meal_date == meal_date, MealEntry.slot == slot,
    ).with_for_update())
    if entry.completed_at:
        raise HTTPException(409, "A completed meal cannot be edited.")
    collection = {recipe["id"]: recipe for recipe in recipe_collection(db)}
    if not set(data.recipe_ids).issubset(collection):
        raise HTTPException(422, "One or more selected recipes could not be found.")
    selected = [collection[recipe_id] for recipe_id in data.recipe_ids]
    meal = next(item for item in calendar_view(db, household_id, meal_date, meal_date) if item["slot"] == slot)
    conflicts = menu_conflicts(meal, selected)
    if conflicts:
        raise HTTPException(422, " ".join(item["message"] for item in conflicts))
    db.execute(delete(MealRecipe).where(MealRecipe.meal_id == entry.id, MealRecipe.household_id == household_id))
    db.add_all(MealRecipe(meal_id=entry.id, household_id=household_id, recipe_id=recipe_id, position=index)
               for index, recipe_id in enumerate(data.recipe_ids))


def current_time():
    """A dependency so tests can control the clock without depending on today."""
    return datetime.now(timezone.utc)


@router.get("/schedule")
def today_tomorrow(household_id: int, start_date: date | None = None,
                   now: datetime = Depends(current_time), user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    household = db.get(Household, household_id)
    today = now.astimezone(ZoneInfo(household.timezone)).date()
    start = start_date or today
    if start == date.max:
        raise HTTPException(422, "Choose a start date before 9999-12-31.")
    end = start + timedelta(days=1)
    meals = calendar_view(db, household_id, start, end)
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


def write_meal(db, household_id, meal_date, slot, data, user):
    require_household(household_id, user, db, edit=True)
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    existing = db.scalar(select(MealEntry).where(MealEntry.household_id == household_id,
                         MealEntry.meal_date == meal_date, MealEntry.slot == slot))
    if existing and existing.completed_at:
        raise HTTPException(409, "A completed meal cannot be edited.")
    diners = db.scalars(select(Diner).where(Diner.household_id == household_id)).all()
    allowed = {diner.id for diner in diners if slot in diner.meal_slots}
    if not set(data.absent_diner_ids).issubset(allowed):
        raise HTTPException(422, "Eating-out selections must be usual diners for this household meal.")

    values = data.model_dump(exclude={"absent_diner_ids"})
    # An upsert locks the unique household/date/slot row until commit, including
    # concurrent first saves. Replace absences in that same transaction.
    statement = insert(MealEntry).values(household_id=household_id, meal_date=meal_date, slot=slot, **values)
    meal_id = db.scalar(statement.on_conflict_do_update(
        constraint="uq_meal_household_date_slot", set_=values,
    ).returning(MealEntry.id))
    db.execute(delete(MealAbsence).where(MealAbsence.meal_id == meal_id, MealAbsence.household_id == household_id))
    db.add_all(MealAbsence(meal_id=meal_id, diner_id=diner_id, household_id=household_id) for diner_id in data.absent_diner_ids)
