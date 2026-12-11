"""Household confirmation reuses the menu writer and cook notification record."""
from fastapi import HTTPException
from sqlalchemy import select

from app.core.auth import require_household
from app.core.revisions import check_revision
from app.features.households.models import Household
from app.features.meal_planning.service import calendar_view, write_dish_request
from app.features.meal_planning.schemas import DishRequestInput
from app.features.recipes.schemas import MenuInput
from app.features.recipes.service import write_menu
from app.features.recipes.catalog import recipe_collection


def confirm_household_menu(db, household_id, day, slot, data, user, now):
    require_household(household_id, user, db, action='menus.confirm')
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    meal = next(m for m in calendar_view(db, household_id, day, day) if m['slot'] == slot)
    if meal['skipped'] or meal['completed_at'] or not meal['portions']:
        raise HTTPException(409, 'Only an active meal can be confirmed.')
    check_revision(data.expected_version, meal,
                   unchanged=data.recipe_ids == [r['id'] for r in meal['menu']], label='Meal')
    eligible = {r['id'] for r in recipe_collection(db) if slot in r['meal_slots']}
    if not set(data.recipe_ids).issubset(eligible):
        raise HTTPException(422, 'Choose dishes available for this meal slot.')
    # The household lock covers both writes. Re-read after the request changes
    # its revision; only the outer transaction commits the confirmed menu.
    write_dish_request(db, household_id, day, slot,
                       DishRequestInput(recipe_ids=data.recipe_ids, expected_version=meal['version']), user, now)
    db.flush()
    write_menu(db, household_id, day, slot, MenuInput(recipe_ids=data.recipe_ids), user, action='menus.confirm')


def save_proposed_menu(db, household_id, day, slot, data, user, now):
    member = require_household(household_id, user, db, action='menus.plan')
    if member.role == 'household':
        confirm_household_menu(db, household_id, day, slot, data, user, now)
    else:
        write_menu(db, household_id, day, slot, data, user)
