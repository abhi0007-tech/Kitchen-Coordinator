"""Capability-scoped entry and role switching for isolated demos."""
import secrets
from datetime import datetime, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.auth import SESSION_SECONDS, current_user, token_hash, require_household
from app.db.session import get_db
from app.core.config import get_settings
from app.features.households.models import User
from app.core.clock import current_time
from app.demo.models import DemoSession
from app.demo.seed import seed_session
from app.demo.sessions import issue_login

router = APIRouter(prefix='/api/demo', tags=['Isolated demo'])
DEMO_COOKIE = 'kitchen_demo'


@router.post('/start')
def start(request: Request, response: Response, scenario: Literal['standard', 'submission'] = 'standard',
          now: datetime = Depends(current_time), db: Session = Depends(get_db)):
    if not get_settings().demo_enabled:
        raise HTTPException(404, 'Demo is disabled.')
    capability = request.cookies.get(DEMO_COOKIE)
    row = db.scalar(select(DemoSession).where(DemoSession.token_hash == token_hash(capability)).with_for_update()) if capability else None
    if row is None or row.expires_at <= now:
        capability = secrets.token_urlsafe(32)
        if scenario == 'submission':
            from app.demo.submission import seed_submission
            house, owner, cook, friday, saturday = seed_submission(db, now)
        else:
            house, owner, cook, friday, saturday = seed_session(db, now)
        row = DemoSession(token_hash=token_hash(capability), household_id=house.id, owner_id=owner.id, cook_id=cook.id,
                          active_role='household', friday=friday, saturday=saturday,
                          expires_at=now + timedelta(seconds=SESSION_SECONDS))
        db.add(row); db.flush()
    response.set_cookie(DEMO_COOKIE, capability, max_age=max(0, int((row.expires_at - now).total_seconds())),
                        httponly=True, samesite='strict', secure=get_settings().cookie_secure, path='/api')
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
