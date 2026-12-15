"""Shared week board and private, atomic weekly menu drafts for either role."""
from datetime import date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.llm import ModelUnavailable
from app.ai.dependencies import get_ai_model
from app.ai.models import AssistantDraft
from app.ai.schemas import ConfirmInput
from app.ai.usage import reserve_calls
from app.ai.weekly import (WeekInput, WeekEdit, apply_menus, context, draft_view, fingerprint,
                           monday, prepare, seasonal_guide, suggest, validate)
from app.core.auth import current_user, require_household
from app.core.clock import current_time
from app.core.permissions import can_perform
from app.core.config import get_settings
from app.db.session import get_db
from app.features.groceries.purchasing_service import lock_household
from app.features.households.models import Household, User
from app.features.meal_planning.service import calendar_view
from app.features.recipes.catalog import recipe_collection

router = APIRouter(prefix='/api/households/{household_id}/weekly-plan', tags=['Weekly meal plan'])


def find(db, household_id, user, draft_id):
    require_household(household_id, user, db, action='menus.plan')
    row = db.scalar(select(AssistantDraft).where(AssistantDraft.id == draft_id,
                    AssistantDraft.household_id == household_id, AssistantDraft.user_id == user.id))
    if not row or row.context.get('kind') != 'weekly':
        raise HTTPException(404, 'Weekly draft not found.')
    return row


def version(row, value):
    if row.version != value or row.status != 'preview':
        raise HTTPException(409, jsonable_encoder({'message': 'Review the latest weekly draft.', 'current': draft_view(row)}))


@router.get('')
def board(household_id: int, start: date | None = None, region: str = Query('North India', pattern='^(North India|South India|Western India)$'),
          now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    member = require_household(household_id, user, db, action='meals.read')
    house = db.get(Household, household_id)
    today = now.astimezone(ZoneInfo(house.timezone)).date()
    start = monday(start or today)
    end = start + timedelta(days=6)
    meals = calendar_view(db, household_id, start, end)
    from app.demo.integration import model_mode
    mode = model_mode(db, user.id)
    samples = []
    if mode == 'demo':
        from app.demo.model import weekly_example
        _, payload, _ = context(db, household_id, {'start': start.isoformat(), 'region': region,
                                                 'diet': 'vegetarian', 'available_minutes': 90})
        samples = weekly_example(payload)
    draft = None
    if can_perform(member.role, 'menus.plan'):
        candidates = db.scalars(select(AssistantDraft).where(AssistantDraft.household_id == household_id,
            AssistantDraft.user_id == user.id, AssistantDraft.status == 'preview').order_by(AssistantDraft.updated_at.desc()).limit(30))
        draft = next((draft_view(r) for r in candidates if r.context.get('kind') == 'weekly' and r.context['options']['start'] == start.isoformat()), None)
    return {'start': start, 'end': end, 'today': today, 'timezone': house.timezone, 'meals': meals,
            'recipes': recipe_collection(db), 'guide': seasonal_guide(start, region), 'draft': draft,
            'mode': mode, 'available': mode == 'demo' or get_settings().provider_available,
            'samples': samples}


@router.post('/drafts', status_code=201)
def generate(household_id: int, data: WeekInput, now: datetime = Depends(current_time),
             user: User = Depends(current_user), db: Session = Depends(get_db), model=Depends(get_ai_model)):
    member = require_household(household_id, user, db, action='assistant.use')
    if not can_perform(member.role, 'menus.plan'):
        raise HTTPException(403, 'This account cannot plan menus for the selected household.')
    options = data.model_dump(mode='json', exclude={'client_key'})
    options['start'] = monday(data.start).isoformat()
    house = db.get(Household, household_id)
    today = now.astimezone(ZoneInfo(house.timezone)).date()
    if not today - timedelta(days=31) <= data.start <= today + timedelta(days=366):
        raise HTTPException(422, 'Choose a week within the next year or previous month.')
    def prior():
        row = db.scalar(select(AssistantDraft).where(AssistantDraft.household_id == household_id,
            AssistantDraft.user_id == user.id, AssistantDraft.client_key == str(data.client_key)))
        if row and (row.context.get('kind') != 'weekly' or row.context.get('options') != options):
            raise HTTPException(409, 'This request key is already used. Start a new request.')
        return row
    if row := prior():
        return draft_view(row)
    _, payload, _ = context(db, household_id, options)
    if not payload['targets']:
        raise HTTPException(422, 'No empty, active meals have eligible dishes. Open a meal to edit its menu or review its rules.')
    settings = get_settings()
    reserve_calls(db, household_id, user.id, now, settings.llm_max_retries + 1 if model.mode == 'provider' else 1)
    require_household(household_id, user, db, action='assistant.use')
    try:
        menus = suggest(model, payload)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from None
    except Exception:
        raise HTTPException(503, 'Weekly suggestions are unavailable. Saved meals are unchanged; open any meal to choose dishes manually.') from None
    validate(menus, payload)
    lock_household(db, household_id)
    require_household(household_id, user, db, action='menus.plan')
    if row := prior():
        return draft_view(row)
    row = AssistantDraft(id=str(uuid4()), household_id=household_id, user_id=user.id,
        client_key=str(data.client_key), anchor_date=today, context={'kind': 'weekly', '_mode': model.mode, 'options': options},
        messages=[], intent={}, proposal={}, preview={}, created_at=now, updated_at=now)
    # A household can edit attendance while the provider is working. Preview
    # against current records, preserving any menu saved during that call.
    prepare(db, row, user, menus, now, stale=True)
    row.preview = {**row.preview, 'message': None}
    db.add(row)
    db.commit()
    return draft_view(row)


@router.patch('/drafts/{draft_id}')
def edit(household_id: int, draft_id: str, data: WeekEdit, now: datetime = Depends(current_time),
         user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='menus.plan')
    lock_household(db, household_id)
    row = find(db, household_id, user, draft_id)
    version(row, data.version)
    prepare(db, row, user, data.model_dump(mode='json')['menus'], now)
    db.commit()
    return draft_view(row)


@router.post('/drafts/{draft_id}/confirm')
def confirm(household_id: int, draft_id: str, data: ConfirmInput, now: datetime = Depends(current_time),
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='menus.plan')
    lock_household(db, household_id)
    row = find(db, household_id, user, draft_id)
    if row.status == 'confirmed':
        return draft_view(row)
    version(row, data.version)
    if fingerprint(db, household_id, row.context['options']) != row.base_token:
        prepare(db, row, user, row.proposal['menus'], now, stale=True)
        db.commit()
        raise HTTPException(409, jsonable_encoder({'message': 'Kitchen records changed. Review the refreshed week before confirming.', 'current': draft_view(row)}))
    if not row.proposal['menus']:
        raise HTTPException(422, 'No suggestions remain to save. Discard this draft and choose dishes manually.')
    apply_menus(db, household_id, user, row.proposal['menus'], now)
    row.status, row.updated_at = 'confirmed', now
    db.commit()
    return draft_view(row)


@router.post('/drafts/{draft_id}/discard')
def discard(household_id: int, draft_id: str, data: ConfirmInput, now: datetime = Depends(current_time),
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='menus.plan')
    lock_household(db, household_id)
    row = find(db, household_id, user, draft_id)
    if row.status == 'discarded':
        return draft_view(row)
    version(row, data.version)
    row.status, row.updated_at = 'discarded', now
    db.commit()
    return draft_view(row)
