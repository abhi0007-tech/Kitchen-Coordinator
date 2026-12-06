"""Isolated, repeatable browser demos. No shared password or arbitrary role IDs."""
import os
import secrets
from datetime import datetime, timedelta, timezone, time
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from typing import Literal
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.auth import (COOKIE, SESSION_SECONDS, current_user, password_hash,
                      token_hash, user_view, require_household)
from app.database import get_db
from app.models import (DemoSession, Diner, ExternalOrderLine, FoodRule, Household,
                        LoginSession, Membership, PantryBalance, User)
from app.planning import current_time, write_meal, write_menu
from app.recipes import seed_recipes, recipe_collection
from app.schemas import MealInput, MenuInput

router = APIRouter(prefix='/api/demo', tags=['Isolated demo'])
DEMO_COOKIE = 'kitchen_demo'


def demo_for_user(db, user_id):
    return db.scalar(select(DemoSession).where(or_(DemoSession.owner_id == user_id, DemoSession.cook_id == user_id)))


def metadata(row):
    return {'friday': row.friday.isoformat(), 'saturday': row.saturday.isoformat(),
            'expires_at': row.expires_at.isoformat(), 'isolated': True}


def seed_session(db, now):
    """Called once per new capability, in the same transaction as its login."""
    seed_recipes(db)
    suffix = uuid4().hex
    house = Household(name="Anita's demo kitchen", timezone='Asia/Kolkata')
    # Unknown random passwords; these identities are accessible only by capability.
    encoded = password_hash(secrets.token_urlsafe(48))
    owner = User(name='Anita', email=f'owner-{suffix}@demo.invalid', password_hash=encoded)
    cook = User(name='Priya', email=f'cook-{suffix}@demo.invalid', password_hash=encoded)
    db.add_all([house, owner, cook]); db.flush()
    db.add_all([Membership(household_id=house.id, user_id=owner.id, role='household'),
                Membership(household_id=house.id, user_id=cook.id, role='cook')])
    diners = [Diner(household_id=house.id, name=name, meal_slots=['breakfast', 'lunch', 'dinner'])
              for name in ['Anita', 'Rahul', 'Meera', 'Arjun']]
    db.add_all(diners); db.flush()
    today = now.astimezone(ZoneInfo(house.timezone)).date()
    friday = today + timedelta(days=(4 - today.weekday()) % 7)
    saturday = friday + timedelta(days=1)
    write_meal(db, house.id, friday, 'dinner', MealInput(
        absent_diner_ids=[diners[0].id, diners[1].id], serving_time=time(19)), owner)
    catalog = {r['slug']: r['id'] for r in recipe_collection(db)}
    write_menu(db, house.id, friday, 'dinner', MenuInput(recipe_ids=[catalog['jeera-rice']]), cook)
    write_meal(db, house.id, saturday, 'dinner', MealInput(), owner)
    common = dict(household_id=house.id, schedule='always', weekdays=[], meal_slots=['breakfast', 'lunch', 'dinner'])
    db.add_all([
        FoodRule(**common, description='Use organic vegetables', category='grocery', strictness='required'),
        FoodRule(**{**common, 'schedule': 'weekdays', 'weekdays': [1]}, description='Vegetarian Tuesdays',
                 category='dietary', strictness='required', required_tags=['vegetarian']),
    ])
    for name, unit, quantity in [('uncooked rice', 'g', 500), ('dry dal', 'g', 0), ('cumin', 'g', 10),
                                  ('water', 'ml', 10000), ('oil', 'ml', 500), ('ghee', 'g', 100), ('turmeric', 'g', 20)]:
        db.add(PantryBalance(household_id=house.id, ingredient_key=name, unit=unit,
                            state='confirmed', quantity=quantity, checked_at=now))
    db.add(ExternalOrderLine(household_id=house.id, client_key=str(uuid4()), ingredient_key='uncooked rice',
                            unit='g', outstanding_quantity=300, ordered_quantity=300, actual_cost=None,
                            expected_arrival=datetime.combine(saturday, time(17), ZoneInfo(house.timezone)), status='outstanding'))
    return house, owner, cook, friday, saturday


def issue_login(db, request, response, row):
    old = request.cookies.get(COOKIE)
    if old:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(old)))
    user_id = row.owner_id if row.active_role == 'household' else row.cook_id
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=token_hash(token), user_id=user_id, expires_at=row.expires_at))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite='strict',
                        secure=os.getenv('COOKIE_SECURE', 'false').lower() == 'true', path='/api')
    return user_view(db.get(User, user_id), db)


@router.post('/start')
def start(request: Request, response: Response, now: datetime = Depends(current_time), db: Session = Depends(get_db)):
    if os.getenv('DEMO_ENABLED', 'true').lower() != 'true':
        raise HTTPException(404, 'Demo is disabled.')
    capability = request.cookies.get(DEMO_COOKIE)
    row = db.scalar(select(DemoSession).where(DemoSession.token_hash == token_hash(capability)).with_for_update()) if capability else None
    if row is None or row.expires_at <= now:
        capability = secrets.token_urlsafe(32)
        house, owner, cook, friday, saturday = seed_session(db, now)
        row = DemoSession(token_hash=token_hash(capability), household_id=house.id, owner_id=owner.id, cook_id=cook.id,
                          active_role='household', friday=friday, saturday=saturday,
                          expires_at=now + timedelta(seconds=SESSION_SECONDS))
        db.add(row); db.flush()
    response.set_cookie(DEMO_COOKIE, capability, max_age=max(0, int((row.expires_at - now).total_seconds())),
                        httponly=True, samesite='strict', secure=os.getenv('COOKIE_SECURE', 'false').lower() == 'true', path='/api')
    return issue_login(db, request, response, row)


class RoleInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    role: Literal['household', 'cook']


@router.post('/role')
def switch_role(data: RoleInput, request: Request, response: Response, user: User = Depends(current_user),
                now: datetime = Depends(current_time), db: Session = Depends(get_db)):
    capability = request.cookies.get(DEMO_COOKIE)
    row = db.scalar(select(DemoSession).where(DemoSession.token_hash == token_hash(capability)).with_for_update()) if capability else None
    if row is None or row.expires_at <= now or user.id not in (row.owner_id, row.cook_id):
        raise HTTPException(403, 'Role switching is available only within your own demo session.')
    target = row.owner_id if data.role == 'household' else row.cook_id
    member = require_household(row.household_id, db.get(User, target), db)
    if member.role != data.role:
        raise HTTPException(403, 'This demo role is no longer available.')
    row.active_role = data.role
    return issue_login(db, request, response, row)
