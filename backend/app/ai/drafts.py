"""Private draft lifecycle, clarification and preview preparation."""

import re
from datetime import datetime, timezone

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select

from app.ai.graph import run_workflow
from app.ai.models import AssistantDraft
from app.ai.proposals import Resolver, build_preview, model_context
from app.ai.schemas import AssistantIntent, Clarification
from app.ai.usage import reserve_calls
from app.core.auth import require_household
from app.core.config import get_settings
from app.features.groceries.purchasing_service import digest
from app.features.households.models import Diner
from app.features.recipes.catalog import recipe_collection
from app.integrations.llm import ModelUnavailable


def find_draft(db, household_id, user, draft_id):
    require_household(household_id, user, db, action='assistant.use')
    row = db.scalar(select(AssistantDraft).where(AssistantDraft.id == draft_id,
                    AssistantDraft.household_id == household_id, AssistantDraft.user_id == user.id))
    if row is None or row.context.get('kind') == 'weekly':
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


def current_meals(db, row, user):
    resolver = Resolver(db, row.household_id, user, row.anchor_date, row.context)
    return [resolver.before[resolver.target(target['date'], target['slot'])]
            for target in row.proposal.get('targets', [])]


def prepare(db, row, user, intent, steps, now, question=None, *, stale=False):
    require_household(row.household_id, user, db, action='assistant.draft')
    if question:
        stamp(row, intent, {}, {'question': question, 'steps': steps}, '', now, 'clarifying')
        return
    try:
        proposal, preview, base = build_preview(db, row.household_id, user, intent,
                                               row.anchor_date, row.context, row.id, now)
        stamp(row, intent, proposal, {**preview, 'steps': steps}, base, now, 'preview')
    except Clarification as error:
        updated = {'current_meals': jsonable_encoder(current_meals(db, row, user))} if stale else {}
        stamp(row, intent, {}, {'question': error.question, 'steps': steps, **updated}, '', now, 'clarifying')
    except ValueError:
        raise HTTPException(422, 'The proposed values are invalid. Check the local time, quantity and unit, then preview again.') from None
    except HTTPException as error:
        if not stale or error.status_code not in (409, 422):
            raise
        current = current_meals(db, row, user)
        stamp(row, intent, {}, {'question': f'The updated kitchen no longer accepts this proposal: {error.detail}',
                               'current_meals': jsonable_encoder(current), 'steps': steps}, '', now, 'clarifying')


def generate(db, row, user, messages, model, *, now=None):
    # Context contains only this authorized household's operational data.
    context = model_context(Resolver(db, row.household_id, user, row.anchor_date, row.context))
    def planning(intent):
        resolver = Resolver(db, row.household_id, user, row.anchor_date, row.context)
        return resolver.resolve(intent, include_menus=False)[1]
    try:
        class AuthorizedModel:
            calls = 0

            def complete(self, schema, instructions, payload):
                # A workflow can make several calls; recheck before each one.
                require_household(row.household_id, user, db, action='assistant.use')
                self.calls += 1
                if self.calls > 3:
                    raise ModelUnavailable('The assistant call limit was reached. Use manual menu selection.')
                settings = get_settings()
                reserve_calls(db, row.household_id, user.id, now or datetime.now(timezone.utc),
                              settings.llm_max_retries + 1 if model.mode == 'provider' else 1)
                require_household(row.household_id, user, db, action='assistant.use')
                result = model.complete(schema, instructions, payload)
                return schema.model_validate(result.model_dump(mode='json') if hasattr(result, 'model_dump') else result)

        result = run_workflow(AuthorizedModel(), context, messages, row.intent, planning)
        require_household(row.household_id, user, db, action='assistant.use')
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
