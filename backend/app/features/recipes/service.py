"""Permission-checked ordered menu writes on the existing meal records."""

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.core.auth import require_household
from app.core.revisions import check_revision
from app.features.households.models import Household
from app.features.meal_planning.models import MealEntry
from app.features.meal_planning.service import calendar_view
from app.features.recipes.catalog import recipe_collection
from app.features.recipes.menu import menu_conflicts
from app.features.recipes.models import MealRecipe


def write_menu(db, household_id, meal_date, slot, data, user, *, action='menus.write'):
    require_household(household_id, user, db, action=action)
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    # Preserve attendance/time when a default meal gets its first menu. Both
    # menu writers and Phase 2 attendance upserts lock the same meal row.
    db.execute(insert(MealEntry).values(household_id=household_id, meal_date=meal_date, slot=slot)
               .on_conflict_do_nothing(constraint="uq_meal_household_date_slot"))
    entry = db.scalar(select(MealEntry).where(
        MealEntry.household_id == household_id, MealEntry.meal_date == meal_date, MealEntry.slot == slot,
    ).with_for_update().execution_options(populate_existing=True))
    if entry.completed_at:
        raise HTTPException(409, "A completed meal cannot be edited.")
    collection = {recipe["id"]: recipe for recipe in recipe_collection(db)}
    if not set(data.recipe_ids).issubset(collection):
        raise HTTPException(422, "One or more selected recipes could not be found.")
    selected = [collection[recipe_id] for recipe_id in data.recipe_ids]
    meal = next(item for item in calendar_view(db, household_id, meal_date, meal_date) if item["slot"] == slot)
    check_revision(data.expected_version, meal,
                   unchanged=data.recipe_ids == [recipe['id'] for recipe in meal['menu']], label='Meal')
    conflicts = menu_conflicts(meal, selected)
    if conflicts:
        raise HTTPException(422, " ".join(item["message"] for item in conflicts))
    db.execute(delete(MealRecipe).where(MealRecipe.meal_id == entry.id, MealRecipe.household_id == household_id))
    db.add_all(MealRecipe(meal_id=entry.id, household_id=household_id, recipe_id=recipe_id, position=index)
               for index, recipe_id in enumerate(data.recipe_ids))
