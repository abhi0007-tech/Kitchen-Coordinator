"""Shared calendar serialization, food-rule applicability and attendance writes."""

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.core.auth import require_household
from app.core.revisions import check_revision, meal_revision
from app.features.households.models import Diner, Household
from app.features.meal_planning.models import FoodRule, MealAbsence, MealEntry
from app.features.meal_planning.defaults import serving_time
from app.features.recipes.catalog import recipe_collection
from app.features.recipes.menu import enrich_menu, schedule_one_cook, menu_conflicts
from app.features.recipes.models import MealRecipe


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


def calendar_view(db, household_id, start, end, *, include_earlier=False, lock_read=False):
    # Only read-only entry points take a shared lock. AI generation must not
    # hold a read lock across a provider call and later upgrade it to a write.
    query = select(Household).where(Household.id == household_id)
    household = db.scalar(query.with_for_update(read=True) if lock_read else query)
    recipes = {recipe["id"]: recipe for recipe in recipe_collection(db)}
    selections = db.execute(select(MealRecipe.meal_id, MealRecipe.recipe_id).join(
        MealEntry, MealEntry.id == MealRecipe.meal_id,
    ).where(MealRecipe.household_id == household_id).order_by(MealRecipe.meal_id, MealRecipe.position)).all()
    menus = {}
    for meal_id, recipe_id in selections:
        menus.setdefault(meal_id, []).append(recipes[recipe_id])
    diners = db.scalars(select(Diner).where(Diner.household_id == household_id).order_by(Diner.id)).all()
    rules = db.scalars(select(FoodRule).where(FoodRule.household_id == household_id).order_by(FoodRule.id)
                       .execution_options(populate_existing=True)).all()
    # Read each entry and its absences in one statement so a concurrent save
    # cannot mix old guest counts with a new attendance list.
    rows = db.execute(select(MealEntry, MealAbsence.diner_id).outerjoin(
        MealAbsence, MealAbsence.meal_id == MealEntry.id,
    ).where(
        MealEntry.household_id == household_id,
    ).execution_options(populate_existing=True)).all()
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
                "serving_time": serving_time(slot, entry.serving_time if entry else None, household.meal_times),
                "requested_dishes": [recipes[id] for id in (entry.requested_recipe_ids if entry else []) if id in recipes],
                "request_revision": entry.request_revision if entry else 0,
                "dietary_rule": entry.dietary_rule if entry else "",
                "dietary_tags": entry.dietary_tags if entry else [],
                "completed_at": entry.completed_at if entry else None,
                "started_at": entry.started_at if entry else None,
                "portions": calculate_portions([p["id"] for p in usual], absent, guests, skipped),
                "applicable_rules": [rule_view(rule) for rule in rules if applies(rule, day, slot)],
            }
            meal.update(enrich_menu(meal, menus.get(entry.id, []) if entry else [], household.timezone))
            result.append(meal)
    schedule_one_cook(result)
    for meal in result:
        meal['version'] = meal_revision(meal)
    return [meal for meal in result if meal["meal_date"] <= end and (include_earlier or start <= meal["meal_date"])]


def find_rule(db, household_id, rule_id):
    rule = db.scalar(select(FoodRule).where(FoodRule.id == rule_id, FoodRule.household_id == household_id))
    if not rule:
        raise HTTPException(404, "Food preference not found.")
    return rule


def write_meal(db, household_id, meal_date, slot, data, user):
    require_household(household_id, user, db, action='meals.write')
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    existing = db.scalar(select(MealEntry).where(MealEntry.household_id == household_id,
                         MealEntry.meal_date == meal_date, MealEntry.slot == slot).execution_options(populate_existing=True))
    if existing and existing.completed_at:
        raise HTTPException(409, "A completed meal cannot be edited.")
    current = next(meal for meal in calendar_view(db, household_id, meal_date, meal_date) if meal['slot'] == slot)
    values = data.model_dump(exclude={'absent_diner_ids', 'expected_version'})
    values['serving_time'] = serving_time(slot, values['serving_time'] or current['serving_time'])
    unchanged = all(current[key] == value for key, value in values.items()) and current['absent_diner_ids'] == data.absent_diner_ids
    check_revision(data.expected_version, current, unchanged=unchanged, label='Meal')
    diners = db.scalars(select(Diner).where(Diner.household_id == household_id)).all()
    allowed = {diner.id for diner in diners if slot in diner.meal_slots}
    if not set(data.absent_diner_ids).issubset(allowed):
        raise HTTPException(422, "Eating-out selections must be usual diners for this household meal.")

    # An upsert locks the unique household/date/slot row until commit, including
    # concurrent first saves. Replace absences in that same transaction.
    statement = insert(MealEntry).values(household_id=household_id, meal_date=meal_date, slot=slot, **values)
    meal_id = db.scalar(statement.on_conflict_do_update(
        constraint="uq_meal_household_date_slot", set_=values,
    ).returning(MealEntry.id))
    db.execute(delete(MealAbsence).where(MealAbsence.meal_id == meal_id, MealAbsence.household_id == household_id))
    db.add_all(MealAbsence(meal_id=meal_id, diner_id=diner_id, household_id=household_id) for diner_id in data.absent_diner_ids)


def write_dish_request(db, household_id, meal_date, slot, data, user, now):
    # A request is household intent, not permission to save the cook's menu.
    require_household(household_id, user, db, action='meals.write')
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    meal = next(m for m in calendar_view(db, household_id, meal_date, meal_date) if m['slot'] == slot)
    if meal['completed_at'] or meal['skipped'] or not meal['portions']:
        raise HTTPException(409, 'Reopen this meal before requesting dishes.')
    check_revision(data.expected_version, meal, unchanged=data.recipe_ids == [r['id'] for r in meal['requested_dishes']], label='Meal')
    recipes = {r['id']: r for r in recipe_collection(db)}
    if not set(data.recipe_ids).issubset(recipes):
        raise HTTPException(422, 'One or more selected dishes could not be found.')
    selected = [recipes[id] for id in data.recipe_ids]
    conflicts = menu_conflicts(meal, selected)
    if conflicts:
        raise HTTPException(422, ' '.join(c['message'] for c in conflicts))
    if data.recipe_ids == [r['id'] for r in meal['requested_dishes']]:
        return  # Repeated clicks do not send a second notification.
    values = {'requested_recipe_ids': data.recipe_ids,
              'request_revision': meal['request_revision'] + 1, 'request_updated_at': now}
    db.execute(insert(MealEntry).values(household_id=household_id, meal_date=meal_date, slot=slot, **values)
               .on_conflict_do_update(constraint='uq_meal_household_date_slot', set_=values))
