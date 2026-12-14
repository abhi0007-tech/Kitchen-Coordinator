"""Small household overview and defaults; assignment management stays restricted."""
from datetime import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_household
from app.core.revisions import digest
from app.core.schemas import InputModel
from app.db.session import get_db
from app.features.households.models import Household, Diner, Membership, User
from app.features.meal_planning.defaults import MEAL_TIMES

router = APIRouter(prefix='/api/households/{household_id}', tags=['Household settings'])


class SettingsInput(InputModel):
    expected_version: str = Field(pattern=r'^[a-f0-9]{64}$')
    meal_times: dict[str, str]
    grocery_purchaser: Literal['cook', 'household']

    @field_validator('meal_times')
    @classmethod
    def valid_times(cls, values):
        if set(values) != set(MEAL_TIMES):
            raise ValueError('Set breakfast, lunch and dinner times.')
        for value in values.values():
            parsed = time.fromisoformat(value)
            if parsed.tzinfo is not None or parsed.second or parsed.microsecond:
                raise ValueError('Use local hours and minutes.')
        return {slot: time.fromisoformat(value).strftime('%H:%M') for slot, value in values.items()}


def settings_view(db, house):
    values = {'meal_times': {slot: house.meal_times.get(slot, value.strftime('%H:%M')) for slot, value in MEAL_TIMES.items()},
              'grocery_purchaser': house.grocery_purchaser}
    cooks = db.scalars(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.household_id == house.id, Membership.role == 'cook').order_by(User.id))
    return {**values, 'version': digest(values), 'name': house.name, 'timezone': house.timezone,
            'members': [{'id': d.id, 'name': d.name, 'meal_slots': d.meal_slots} for d in db.scalars(
                select(Diner).where(Diner.household_id == house.id).order_by(Diner.id))],
            'cooks': [{'id': cook.id, 'name': cook.name} for cook in cooks]}


@router.get('/settings')
def read_settings(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='preferences.read')
    return settings_view(db, db.get(Household, household_id))


@router.put('/settings')
def save_settings(household_id: int, data: SettingsInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='preferences.write')
    house = db.scalar(select(Household).where(Household.id == household_id).with_for_update().execution_options(populate_existing=True))
    current = settings_view(db, house)
    unchanged = data.meal_times == current['meal_times'] and data.grocery_purchaser == current['grocery_purchaser']
    if data.expected_version != current['version'] and not unchanged:
        raise HTTPException(409, 'Household settings changed. Reload before saving.')
    house.meal_times, house.grocery_purchaser = data.meal_times, data.grocery_purchaser
    db.commit()
    return settings_view(db, house)
