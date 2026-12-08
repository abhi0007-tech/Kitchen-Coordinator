"""Recipe collection and meal menu endpoints."""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_household
from app.core.schemas import Slot
from app.db.session import get_db
from app.features.households.models import User
from app.features.meal_planning.service import calendar_view
from app.features.recipes.catalog import recipe_collection
from app.features.recipes.schemas import MenuInput
from app.features.recipes.service import write_menu


router = APIRouter(prefix="/api/households/{household_id}", tags=["Household planning"])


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
