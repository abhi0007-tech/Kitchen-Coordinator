"""Recipe collection and meal menu endpoints."""

from datetime import date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_household
from app.core.clock import current_time
from app.core.schemas import Slot
from app.db.session import get_db
from app.features.households.models import User
from app.features.meal_planning.service import calendar_view
from app.features.recipes.catalog import recipe_collection
from app.features.recipes.schemas import MenuInput, MealSelectionInput
from app.features.recipes.service import write_menu


router = APIRouter(prefix="/api/households/{household_id}", tags=["Household planning"])


@router.post('/meals/{meal_date}/{slot}/selection')
def confirm_selection(household_id: int, meal_date: date, slot: Slot, data: MealSelectionInput,
        now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    from app.features.recipes.selection import confirm_household_menu
    confirm_household_menu(db, household_id, meal_date, slot, data, user, now)
    db.commit()
    return next(m for m in calendar_view(db, household_id, meal_date, meal_date) if m['slot'] == slot)


@router.get("/recipes")
def list_recipes(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='recipes.read')
    return recipe_collection(db)


@router.put("/meals/{meal_date}/{slot}/menu")
def save_menu(household_id: int, meal_date: date, slot: Slot, data: MenuInput,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    write_menu(db, household_id, meal_date, slot, data, user)
    db.commit()
    return next(item for item in calendar_view(db, household_id, meal_date, meal_date) if item["slot"] == slot)
