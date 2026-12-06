"""Private household/user drafts; no AI node can commit kitchen data."""
import os
import re
from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import current_user, require_household
from app.assistant_graph import run_workflow
from app.assistant_model import get_ai_model, ModelUnavailable
from app.assistant_schemas import (AssistantIntent, Clarification, MessageInput, ReplyInput, EditInput, ConfirmInput)
from app.assistant_service import (Resolver, model_context, build_preview, fingerprint,
                                   apply_proposal, check_permissions)
from app.database import get_db
from app.models import AssistantDraft, Diner, Household, User
from app.planning import current_time
from app.purchasing import digest, lock_household
from app.recipes import recipe_collection

router = APIRouter(prefix='/api/households/{household_id}/assistant', tags=['Kitchen assistant'])


def find_draft(db, household_id, user, draft_id):
    require_household(household_id, user, db)
    row = db.scalar(select(AssistantDraft).where(AssistantDraft.id == draft_id,
                    AssistantDraft.household_id == household_id, AssistantDraft.user_id == user.id))
    if row is None:
        raise HTTPException(404, 'Draft not found.')
    return row


def view(db, row):
    return {'id': row.id, 'status': row.status, 'version': row.version, 'revision': row.revision,
            'anchor_date': row.anchor_date, 'context': row.context, 'mode': row.context.get('_mode', 'provider'),
            'messages': row.messages, 'intent': row.intent, 'preview': row.preview,
            'question': row.preview.get('question'), 'steps': row.preview.get('steps', []),
            'updated_at': row.updated_at,
            'diners': [{'name': d.name} for d in db.scalars(select(Diner).where(Diner.household_id == row.household_id).order_by(Diner.id))],
            'recipes': [{'name': r['name'], 'slug': r['slug']} for r in recipe_collection(db)]}


def ensure_version(db, row, version):
    if row.version != version:
        raise HTTPException(409, jsonable_encoder({'message': 'This draft changed. Review the latest version.', 'current': view(db, row)}))
    if row.status in ('confirmed', 'discarded'):
        raise HTTPException(409, f'This draft is already {row.status}. Start a new request.')


def stamp(row, intent, proposal, preview, base_token, now, status):
    row.intent = intent.model_dump(mode='json')
    row.proposal, row.preview, row.base_token, row.status = proposal, preview, base_token, status
    row.updated_at, row.revision = now, (row.revision or 0) + 1
    row.version = digest({'id': row.id, 'revision': row.revision, 'preview': preview, 'intent': row.intent})


def prepare(db, row, user, intent, steps, now, question=None, *, stale=False):
    if question:
        stamp(row, intent, {}, {'question': question, 'steps': steps}, '', now, 'clarifying')
        return
    try:
        proposal, preview, base = build_preview(db, row.household_id, user, intent,
                                               row.anchor_date, row.context, row.id, now)
        stamp(row, intent, proposal, {**preview, 'steps': steps}, base, now, 'preview')
    except Clarification as error:
        stamp(row, intent, {}, {'question': error.question, 'steps': steps}, '', now, 'clarifying')
    except ValueError:
        raise HTTPException(422, 'The proposed values are invalid. Check the local time, quantity and unit, then preview again.') from None
    except HTTPException as error:
        if not stale or error.status_code not in (409, 422):
            raise
        resolver = Resolver(db, row.household_id, user, row.anchor_date, row.context)
        current = []
        for target in row.proposal.get('targets', []):
            key = resolver.target(target['date'], target['slot'])
            current.append(resolver.before[key])
        stamp(row, intent, {}, {'question': f'The updated kitchen no longer accepts this proposal: {error.detail}',
                               'current_meals': jsonable_encoder(current), 'steps': steps}, '', now, 'clarifying')


def generate(db, row, user, messages, model):
    # Context contains only this authorized household's operational data.
    context = model_context(Resolver(db, row.household_id, user, row.anchor_date, row.context))
    def planning(intent):
        resolver = Resolver(db, row.household_id, user, row.anchor_date, row.context)
        return resolver.resolve(intent, include_menus=False)[1]
    try:
        result = run_workflow(model, context, messages, row.intent, planning)
        intent = AssistantIntent.model_validate(result['intent'])
        # Do not trust an extraction that silently treats '8 people' as guests.
        text = messages[-1]['content'].lower()
        ambiguous = re.search(r'\b(\d+|eight)\s+(people|diners|persons)\b', text)
        if ambiguous and not re.search(r'\b(total|additional|extra)\b', text):
            amount = 8 if ambiguous[1] == 'eight' else int(ambiguous[1])
            for meal in intent.meals:
                if meal.count == amount:
                    meal.count_kind = 'ambiguous'
        return intent, result.get('steps', []), result.get('question')
    except (HTTPException, ModelUnavailable):
        raise
    except Exception:
        raise ModelUnavailable('The assistant returned an unusable response. Saved kitchen data is unchanged; retry or use the manual forms.') from None


@router.get('/config')
def config(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    from app.demo import demo_for_user
    demo = demo_for_user(db, user.id)
    mode = os.getenv('DEMO_AI_MODE', 'demo') if demo else os.getenv('AI_MODEL_MODE', 'provider')
    return {'mode': mode, 'available': mode == 'demo' or bool(os.getenv('LLM_API_KEY') or os.getenv('OPENAI_API_KEY'))}


@router.get('/drafts')
def list_drafts(household_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    return [{'id': row.id, 'status': row.status, 'context': row.context, 'updated_at': row.updated_at}
            for row in db.scalars(select(AssistantDraft).where(AssistantDraft.household_id == household_id,
                AssistantDraft.user_id == user.id, AssistantDraft.status.in_(['preview', 'clarifying']))
                .order_by(AssistantDraft.updated_at.desc()).limit(10))]


@router.get('/drafts/{draft_id}')
def read_draft(household_id: int, draft_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return view(db, find_draft(db, household_id, user, draft_id))


@router.post('/drafts', status_code=201)
def message(household_id: int, data: MessageInput, now: datetime = Depends(current_time),
            user: User = Depends(current_user), db: Session = Depends(get_db), model=Depends(get_ai_model)):
    require_household(household_id, user, db)
    prior = db.scalar(select(AssistantDraft).where(AssistantDraft.household_id == household_id,
                      AssistantDraft.user_id == user.id, AssistantDraft.client_key == str(data.client_key)))
    if prior:
        if prior.messages[0]['content'] != data.message or {k: v for k, v in prior.context.items() if not k.startswith('_')} != data.context.model_dump(mode='json'):
            raise HTTPException(409, 'This message key is already used. Start a new request.')
        return view(db, prior)
    household = db.get(Household, household_id)
    from app.demo import demo_for_user
    demo = demo_for_user(db, user.id)
    # Freeze only demo request interpretation to the displayed scenario's
    # Thursday. The production calendar and real household clock stay intact.
    anchor = demo.friday - timedelta(days=1) if demo else now.astimezone(ZoneInfo(household.timezone)).date()
    row = AssistantDraft(id=str(uuid4()), household_id=household_id, user_id=user.id,
                         client_key=str(data.client_key), status='clarifying',
                         anchor_date=anchor,
                         context={**data.context.model_dump(mode='json'), '_mode': model.mode},
                         intent={}, messages=[{'role': 'user', 'content': data.message, 'key': str(data.client_key)}],
                         proposal={}, preview={}, created_at=now, updated_at=now)
    try:
        intent, steps, question = generate(db, row, user, row.messages, model)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from None
    lock_household(db, household_id)
    # A concurrent retry can finish while this model call is in flight.
    prior = db.scalar(select(AssistantDraft).where(AssistantDraft.household_id == household_id,
                      AssistantDraft.user_id == user.id, AssistantDraft.client_key == str(data.client_key)))
    if prior:
        if prior.messages[0]['content'] != data.message or {k: v for k, v in prior.context.items() if not k.startswith('_')} != data.context.model_dump(mode='json'):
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
        intent, steps, question = generate(db, row, user, messages, model)
    except ModelUnavailable as error:
        raise HTTPException(503, str(error)) from None
    lock_household(db, household_id)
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
    require_household(household_id, user, db)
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
    require_household(household_id, user, db)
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
    require_household(household_id, user, db)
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
