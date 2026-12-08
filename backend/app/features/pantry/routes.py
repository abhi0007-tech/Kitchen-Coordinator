"""Household pantry reads and cook-only checks."""

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_household
from app.core.clock import current_time
from app.db.session import get_db
from app.features.households.models import User
from app.features.pantry.models import PantryBalance
from app.features.pantry.schemas import PantryInput
from app.features.pantry.service import pantry_view, write_pantry


router = APIRouter(prefix="/api/households/{household_id}", tags=["Pantry and groceries"])


@router.get("/pantry")
def read_pantry(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='pantry.read')
    return [pantry_view(row) for row in db.scalars(select(PantryBalance).where(
        PantryBalance.household_id == household_id).order_by(PantryBalance.ingredient_key, PantryBalance.unit))]


@router.put("/pantry")
def check_pantry(household_id: int, data: PantryInput, now: datetime = Depends(current_time),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    row_id = write_pantry(db, household_id, data, user, now)
    db.commit()
    return pantry_view(db.get(PantryBalance, row_id))
