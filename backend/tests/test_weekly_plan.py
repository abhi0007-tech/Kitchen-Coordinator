"""Offline weekly planning through FastAPI, real LangGraph and PostgreSQL."""
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.dependencies import get_ai_model
from app.ai.models import AssistantDraft
from app.core.clock import current_time
from app.demo.model import DemoModel, weekly_example
from app.features.households.models import Membership
from app.main import app
from test_groceries import base, meal_path, SATURDAY

WEEK = '2026-11-30'
NOW = datetime(2026, 12, 3, 8, tzinfo=timezone.utc)


class Model:
    mode = 'stub'

    def __init__(self):
        self.calls = []
        self.change = None

    def complete(self, schema, instructions, payload):
        self.calls.append(deepcopy(payload))
        menus = weekly_example(payload)
        if self.change:
            self.change(menus, payload)
        return schema(menus=menus)


@pytest.fixture
def weekly(clients):
    model = Model()
    app.dependency_overrides[get_ai_model] = lambda: model
    app.dependency_overrides[current_time] = lambda: NOW
    return clients['household'], clients['cook'], clients['other'], model


def url(client, suffix=''):
    return base(client) + '/weekly-plan' + suffix


def generate(cook, **changes):
    return cook.post(url(cook, '/drafts'), json={'client_key': str(uuid4()), 'start': WEEK, **changes})


def action(cook, row, action='confirm'):
    return cook.post(url(cook, f'/drafts/{row["id"]}/{action}'), json={'version': row['version']})


def board(client):
    response = client.get(url(client), params={'start': WEEK})
    assert response.status_code == 200, response.text
    return response.json()


def test_weekly_preview_confirm_retry_and_shared_board(weekly):
    home, cook, _, model = weekly
    assert home.put(meal_path(home), json={'guest_count': 8, 'is_party': True, 'serving_time': '19:00', 'dietary_rule': 'Vegetarian'}).status_code == 200
    before = board(home)['meals']
    result = generate(cook)
    assert result.status_code == 201, result.text
    draft = result.json()
    assert draft['status'] == 'preview' and len(draft['menus']) == 21
    assert board(home)['meals'] == before
    assert board(cook)['draft']['id'] == draft['id']
    assert len(model.calls) == 1 and model.calls[0]['guide']['season'] == 'winter'
    assert 'diners' not in model.calls[0] and 'household_id' not in model.calls[0]
    assert len({r['recipe_ids'][0] for r in draft['menus']}) >= 6
    catalog = {r['id']: r for r in model.calls[0]['catalog']}
    assert all(catalog[r['recipe_ids'][0]]['dish_role'] == 'main' for r in draft['menus'])
    for menu in draft['menus']:
        if catalog[menu['recipe_ids'][0]]['slug'] in {'vegetable-pulao', 'chicken-pulao', 'vegetable-khichdi'}:
            assert len(menu['recipe_ids']) == 1
    assert action(cook, draft).status_code == 200
    saved = board(home)['meals']
    assert all(meal['menu'] for meal in saved)
    assert action(cook, draft).status_code == 200
    assert board(cook)['meals'] == saved
    party = home.get(meal_path(home)).json()
    assert party['portions'] == 12
    for dish in party['menu']:
        assert 'vegetarian' in dish['dietary_tags']
    # No automatic owner approval, purchase, or pantry mutation.
    assert home.get(meal_path(home) + '/party').json()['status'] != 'approved'
    assert home.get(base(home) + '/pantry').json() == []


def test_preserves_saved_menu_and_skip_and_updates_stale_headcount(weekly):
    home, cook, _, _ = weekly
    recipes = cook.get(base(cook) + '/recipes').json()
    dal = next(r for r in recipes if r['slug'] == 'dal-tadka')
    assert cook.put(meal_path(cook, slot='lunch') + '/menu', json={'recipe_ids': [dal['id']]}).status_code == 200
    assert home.put(meal_path(home, slot='breakfast'), json={'skipped': True}).status_code == 200
    draft = generate(cook).json()
    assert len(draft['menus']) == 19
    assert home.put(meal_path(home), json={'guest_count': 8, 'serving_time': '19:00'}).status_code == 200
    stale = action(cook, draft)
    assert stale.status_code == 409, stale.text
    current = stale.json()['detail']['current']
    sat = next(m for m in current['preview']['meals'] if m['meal_date'] == SATURDAY and m['slot'] == 'dinner')
    assert sat['portions'] == 12
    assert home.get(meal_path(home)).json()['menu'] == []
    assert action(cook, current).status_code == 200
    assert home.get(meal_path(home, slot='lunch')).json()['menu'][0]['id'] == dal['id']
    assert home.get(meal_path(home, slot='breakfast')).json()['cooking_tasks'] == []


def test_invalid_recipe_or_nonveg_fails_without_saving(weekly):
    home, cook, _, model = weekly
    with Session(cook.test_connection, join_transaction_mode='create_savepoint') as db:
        before = set(db.scalars(select(AssistantDraft.id)))
    chicken = next(r for r in cook.get(base(cook) + '/recipes').json() if r['slug'] == 'chicken-curry')
    for bad_id in (999999, chicken['id']):
        model.change = lambda menus, payload: menus[0].update(recipe_ids=[bad_id])
        response = generate(cook)
        assert response.status_code == 422, response.text
        assert all(not m['menu'] for m in board(home)['meals'])
    with Session(cook.test_connection, join_transaction_mode='create_savepoint') as db:
        assert set(db.scalars(select(AssistantDraft.id))) == before


def test_discard_is_private_and_manual_selection_survives_failure(weekly):
    home, cook, other, model = weekly
    draft = generate(cook).json()
    assert action(home, draft).status_code == 404  # Another user's private draft.
    other.household_id = cook.household_id
    assert action(other, draft).status_code == 404
    assert cook.get(base(cook) + f'/assistant/drafts/{draft["id"]}').status_code == 404
    assert cook.get(base(cook) + '/assistant/drafts').json() == []
    assert action(cook, draft, 'discard').status_code == 200
    assert action(cook, draft).status_code == 409
    def fail(menus, payload):
        raise RuntimeError('private provider failure')
    model.change = fail
    result = generate(cook)
    assert result.status_code == 503 and 'private provider' not in result.text
    recipes = cook.get(base(cook) + '/recipes').json()
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipes[0]['id']]}).status_code == 200


def test_stale_diet_change_removes_conflicting_dish_and_revocation_blocks(weekly):
    home, cook, _, model = weekly
    draft = generate(cook, diet='mixed').json()
    assert home.put(meal_path(home), json={'dietary_rule': 'Vegan', 'dietary_tags': ['vegan']}).status_code == 200
    response = action(cook, draft)
    assert response.status_code == 409
    current = response.json()['detail']['current']
    assert all(not m['menu'] for m in board(home)['meals'])
    with Session(cook.test_connection, join_transaction_mode='create_savepoint') as db:
        assignment = db.scalar(select(Membership).where(Membership.household_id == cook.household_id, Membership.role == 'cook'))
        db.delete(assignment)
        db.commit()
    assert action(cook, current).status_code == 404
    assert cook.get(url(cook)).status_code == 404


def test_draft_edit_and_weekly_request_idempotency(weekly):
    _, cook, _, model = weekly
    data = {'client_key': str(uuid4()), 'start': WEEK, 'region': 'South India'}
    first = cook.post(url(cook, '/drafts'), json=data).json()
    assert cook.post(url(cook, '/drafts'), json=data).json()['id'] == first['id']
    assert len(model.calls) == 1
    menus = first['menus']
    recipes = board(cook)['recipes']
    breakfast = next(r for r in recipes if r['slug'] == 'besan-chilla')
    menus[0]['recipe_ids'] = [breakfast['id']]
    result = cook.patch(url(cook, f'/drafts/{first["id"]}'), json={'version': first['version'], 'menus': menus})
    assert result.status_code == 200, result.text
    assert result.json()['version'] != first['version']
    assert action(cook, result.json()).status_code == 200


def test_offline_demo_model_uses_structured_weekly_graph(weekly):
    _, cook, _, _ = weekly
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    result = generate(cook)
    assert result.status_code == 201, result.text
    assert result.json()['mode'] == 'demo'


def test_weekly_rules_block_unknown_diets_and_keep_preferences_advisory(weekly):
    home, cook, _, model = weekly
    rules = base(home) + '/rules'
    assert home.post(rules, json={'description': 'Use organic vegetables', 'category': 'grocery',
                                 'strictness': 'preferred'}).status_code == 201
    result = generate(cook)
    assert result.status_code == 201, result.text
    assert any(r['description'] == 'Use organic vegetables' for r in model.calls[0]['targets'][0]['rules'])
    action(cook, result.json(), 'discard')
    assert home.post(rules, json={'description': 'An unsupported special diet', 'category': 'dietary',
                                 'strictness': 'required'}).status_code == 201
    before_calls = len(model.calls)
    assert generate(cook).status_code == 422
    assert len(model.calls) == before_calls
    assert generate(home).status_code == 422  # Same unsupported diet, for either role.
