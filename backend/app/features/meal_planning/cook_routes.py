"""Small persisted cook actions over the shared meal, stock and coverage services."""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_cook
from app.core.clock import current_time
from app.core.revisions import check_revision
from app.core.schemas import InputModel, Slot
from app.db.session import get_db
from app.features.groceries.purchasing_service import lock_household, find_meal, meal_view
from app.features.households.models import User
from app.features.pantry.coverage import requirements, pantry_token, save_coverage
from app.features.pantry.models import PantryBalance
from app.features.pantry.schemas import IngredientInput, PantryInput, Quantity
from app.features.pantry.service import write_pantry, pantry_view
from app.features.pantry.units import canonical

router = APIRouter(prefix='/api/households/{household_id}', tags=['Cooking actions'])


class MealRevision(InputModel):
    expected_version: str = Field(pattern=r'^[a-f0-9]{64}$')


class IngredientCheck(IngredientInput):
    expected_version: str = Field(pattern=r'^[a-f0-9]{64}$')
    pantry_version: str = Field(pattern=r'^[a-f0-9]{64}$')
    state: Literal['available', 'partial', 'missing', 'needs_check']
    quantity: Quantity | None = None

    @model_validator(mode='after')
    def measured_partial(self):
        if self.state == 'partial' and self.quantity is None:
            raise ValueError('Enter the total usable quantity, including its shown unit.')
        if self.state != 'partial' and self.quantity is not None:
            raise ValueError('Only a measured quantity check accepts a quantity.')
        return self


@router.post('/meals/{meal_date}/{slot}/start')
def start_cooking(household_id: int, meal_date: date, slot: Slot, data: MealRevision,
        user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(current_time)):
    require_cook(household_id, user, db, action='meals.complete')
    lock_household(db, household_id)
    entry = find_meal(db, household_id, meal_date, slot)
    meal = meal_view(db, household_id, entry)
    if entry.completed_at or entry.skipped or not meal['menu'] or meal['portions'] <= 0:
        raise HTTPException(422, 'Only a planned, active meal can be started.')
    if meal['needs_review']:
        raise HTTPException(422, 'Resolve the menu dietary conflicts before cooking.')
    if not entry.started_at:
        check_revision(data.expected_version, meal, label='Meal')
        entry.started_at = now
    db.commit()
    return meal_view(db, household_id, entry)


@router.post('/meals/{meal_date}/{slot}/ingredient-check')
def check_ingredient(household_id: int, meal_date: date, slot: Slot, data: IngredientCheck,
        user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(current_time)):
    require_cook(household_id, user, db, action='pantry.write')
    lock_household(db, household_id)
    entry = find_meal(db, household_id, meal_date, slot)
    meal = meal_view(db, household_id, entry)
    check_revision(data.expected_version, meal, label='Meal')
    key, unit, _ = canonical(data.ingredient, data.unit, Decimal(0))
    required = requirements(meal).get((key, unit))
    if entry.completed_at or entry.skipped or not required or meal['portions'] <= 0:
        raise HTTPException(422, 'Check only ingredients needed by this active saved meal.')
    balance = db.scalar(select(PantryBalance).where(PantryBalance.household_id == household_id,
        PantryBalance.ingredient_key == key, PantryBalance.unit == unit))
    before = pantry_view(balance) if balance else None
    if pantry_token(before) != data.pantry_version:
        raise HTTPException(409, 'Ingredient check changed. Reload before checking again.')
    if data.state == 'available':
        if sum(1 for name, _ in requirements(meal) if name == key) > 1:
            raise HTTPException(422, 'Incompatible units need separate measured checks.')
        # A clearly labelled unmeasured check replaces a previous measurement.
        if balance and balance.state == 'confirmed':
            write_pantry(db, household_id, PantryInput(ingredient=key, unit=unit, state='needs_check',
                expected_version=data.pantry_version), user, now)
            db.flush(); db.expire_all()
            balance = db.get(PantryBalance, balance.id)
        save_coverage(db, household_id, entry.id, key, unit, required['quantity'], required['token'],
                      pantry_view(balance) if balance else None, now)
    else:
        state = 'needs_check' if data.state == 'needs_check' else 'confirmed'
        quantity = data.quantity if data.state == 'partial' else Decimal(0) if data.state == 'missing' else None
        write_pantry(db, household_id, PantryInput(ingredient=data.ingredient, unit=data.unit,
            state=state, quantity=quantity, expected_version=data.pantry_version), user, now)
    db.commit()
    return {'status': 'checked'}
