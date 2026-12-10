"""Authenticated assistant drafts, previews and idempotent confirmation endpoints."""

from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.dependencies import get_ai_model
from app.ai.drafts import ensure_version, find_draft, generate, prepare, view
from app.ai.models import AssistantDraft
from app.ai.proposals import apply_proposal, check_permissions, fingerprint
from app.ai.schemas import AssistantIntent, ConfirmInput, EditInput, MessageInput, ReplyInput
from app.core.auth import current_user, require_household
from app.core.clock import current_time
from app.core.config import get_settings
from app.db.session import get_db
from app.features.groceries.purchasing_service import lock_household
from app.features.households.models import Household, User
from app.integrations.llm import ModelUnavailable


router = APIRouter(prefix='/api/households/{household_id}/assistant', tags=['Kitchen assistant'])


@router.get('/config')
def config(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='assistant.use')
    from app.demo.integration import model_mode
    mode = model_mode(db, user.id)
    return {'mode': mode, 'available': mode == 'demo' or get_settings().provider_available}


@router.get('/drafts')
def list_drafts(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='assistant.use')
    return [{'id': row.id, 'status': row.status, 'context': row.context, 'updated_at': row.updated_at}
            for row in db.scalars(select(AssistantDraft).where(AssistantDraft.household_id == household_id,
                AssistantDraft.user_id == user.id, AssistantDraft.status.in_(['preview', 'clarifying']))
                .order_by(AssistantDraft.updated_at.desc()).limit(10)) if row.context.get('kind') != 'weekly']


@router.get('/drafts/{draft_id}')
def read_draft(household_id: int, draft_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return view(db, find_draft(db, household_id, user, draft_id))


@router.post('/drafts', status_code=201)
def message(household_id: int, data: MessageInput, now: datetime = Depends(current_time),
            user: User = Depends(current_user), db: Session = Depends(get_db), model=Depends(get_ai_model)):
    require_household(household_id, user, db, action='assistant.use')
    prior = db.scalar(select(AssistantDraft).where(AssistantDraft.household_id == household_id,
                      AssistantDraft.user_id == user.id, AssistantDraft.client_key == str(data.client_key)))
    if prior:
        if prior.context.get('kind') == 'weekly' or prior.messages[0]['content'] != data.message or {k: v for k, v in prior.context.items() if not k.startswith('_')} != data.context.model_dump(mode='json'):
            raise HTTPException(409, 'This message key is already used. Start a new request.')
        return view(db, prior)
    household = db.get(Household, household_id)
    from app.demo.integration import request_anchor
    anchor = request_anchor(db, user.id, now.astimezone(ZoneInfo(household.timezone)).date())
    row = AssistantDraft(id=str(uuid4()), household_id=household_id, user_id=user.id,
                         client_key=str(data.client_key), status='clarifying',
                         anchor_date=anchor,
                         context={**data.context.model_dump(mode='json'), '_mode': model.mode},
                         intent={}, messages=[{'role': 'user', 'content': data.message, 'key': str(data.client_key)}],
                         proposal={}, preview={}, created_at=now, updated_at=now)
    try:
        intent, steps, question = generate(db, row, user, row.messages, model, now=now)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from None
    lock_household(db, household_id)
    require_household(household_id, user, db, action='assistant.draft')
    # A concurrent retry can finish while this model call is in flight.
    prior = db.scalar(select(AssistantDraft).where(AssistantDraft.household_id == household_id,
                      AssistantDraft.user_id == user.id, AssistantDraft.client_key == str(data.client_key)))
    if prior:
        if prior.context.get('kind') == 'weekly' or prior.messages[0]['content'] != data.message or {k: v for k, v in prior.context.items() if not k.startswith('_')} != data.context.model_dump(mode='json'):
            raise HTTPException(409, 'This message key is already used.')
        return view(db, prior)
    prepare(db, row, user, intent, steps, now, question)
    db.add(row); db.commit()
    return view(db, row)


@router.post('/drafts/{draft_id}/reply')
def reply(household_id: int, draft_id: str, data: ReplyInput, now: datetime = Depends(current_time),
          user: User = Depends(current_user), db: Session = Depends(get_db), model=Depends(get_ai_model)):
    row = find_draft(db, household_id, user, draft_id)
    prior = next((m for m in row.messages if m.get('key') == str(data.client_key)), None)
    if prior:
        if prior['content'] != data.message:
            raise HTTPException(409, 'This reply key is already used for a different message.')
        return view(db, row)
    ensure_version(db, row, data.version)
    if len(row.messages) + 2 > 20:
        raise HTTPException(422, 'Start a new request after 20 clarification messages.')
    messages = row.messages + [{'role': 'assistant', 'content': row.preview.get('question') or 'Review or edit this draft.'},
                              {'role': 'user', 'content': data.message, 'key': str(data.client_key)}]
    old_version = row.version
    try:
        intent, steps, question = generate(db, row, user, messages, model, now=now)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from None
    lock_household(db, household_id)
    require_household(household_id, user, db, action='assistant.draft')
    db.refresh(row)
    if row.version != old_version:
        prior = next((m for m in row.messages if m.get('key') == str(data.client_key)), None)
        if prior and prior['content'] == data.message:
            return view(db, row)
        ensure_version(db, row, old_version)
    prepare(db, row, user, intent, steps, now, question)
    row.messages = messages
    db.commit()
    return view(db, row)


@router.patch('/drafts/{draft_id}')
def edit(household_id: int, draft_id: str, data: EditInput, now: datetime = Depends(current_time),
         user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='assistant.use')
    lock_household(db, household_id)
    row = find_draft(db, household_id, user, draft_id)
    ensure_version(db, row, data.version)
    data.intent.question = None
    prepare(db, row, user, data.intent, row.preview.get('steps', []), now)
    db.commit()
    return view(db, row)


@router.post('/drafts/{draft_id}/discard')
def discard(household_id: int, draft_id: str, data: ConfirmInput, now: datetime = Depends(current_time),
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='assistant.draft')
    lock_household(db, household_id)
    row = find_draft(db, household_id, user, draft_id)
    if row.status == 'discarded':
        return view(db, row)
    ensure_version(db, row, data.version)
    row.status, row.updated_at = 'discarded', now
    db.commit()
    return view(db, row)


@router.post('/drafts/{draft_id}/confirm')
def confirm(household_id: int, draft_id: str, data: ConfirmInput, now: datetime = Depends(current_time),
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='assistant.draft')
    lock_household(db, household_id)
    row = find_draft(db, household_id, user, draft_id)
    check_permissions(db, household_id, user, row.proposal)
    if row.status == 'confirmed':
        return view(db, row)
    ensure_version(db, row, data.version)
    if row.status != 'preview':
        raise HTTPException(422, 'Answer the clarification and review a preview before confirming.')
    base = fingerprint(db, household_id, row.proposal, user, now)
    if base != row.base_token:
        intent, steps = AssistantIntent.model_validate(row.intent), row.preview.get('steps', [])
        prepare(db, row, user, intent, steps, now, stale=True)
        db.commit()
        raise HTTPException(409, jsonable_encoder({'message': 'Kitchen records changed after preview. Review the updated proposal before saving.', 'current': view(db, row)}))
    apply_proposal(db, household_id, user, row.proposal, row.id, now)
    row.status, row.updated_at = 'confirmed', now
    db.commit()
    return view(db, row)
