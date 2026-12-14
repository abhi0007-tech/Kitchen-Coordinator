"""Non-vegetarian intent survives clarification and stays subject to hard rules."""
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.ai.dependencies import get_ai_model
from app.core.clock import current_time
from app.demo.model import DemoModel
from app.main import app
from test_assistant import assistant, confirm, model
from test_groceries import base, meal_path

DAY = '2026-12-14'


@pytest.mark.parametrize('wording', ['non veg', 'non-veg', 'non vegetarian', 'chicken'])
def test_exact_demo_clarification_preserves_nonveg_and_saves_only_on_confirmation(clients, wording):
    home = clients['household']
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 14, 8, tzinfo=timezone.utc)
    path = meal_path(home, DAY)
    before = home.get(path).json()
    response = home.post(assistant(home) + '/drafts', json={
        'client_key': str(uuid4()), 'message': f'Suggest some {wording} dishes',
        'context': {'surface': 'calendar', 'meal_date': DAY}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['status'] == 'clarifying' and 'Which meal' in draft['question']
    assert draft['intent']['menu_requests'][0]['dietary_tags'] == ['non_vegetarian']
    response = home.post(f'{assistant(home)}/drafts/{draft["id"]}/reply', json={
        'client_key': str(uuid4()), 'version': draft['version'], 'message': 'Dinner'})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft['status'] == 'preview', draft
    menu = draft['preview']['meals'][0]['after']['menu']
    assert any('non_vegetarian' in r['dietary_tags'] for r in menu)
    assert any(r['slug'] == 'jeera-rice' for r in menu)
    assert home.get(path).json() == before
    assert confirm(home, draft).status_code == 200
    assert any('non_vegetarian' in r['dietary_tags'] for r in home.get(path).json()['menu'])
    assert clients['cook'].get(path).json()['menu'] == home.get(path).json()['menu']


def test_nonveg_request_explains_vegetarian_rule_and_accepts_alternative(clients):
    home = clients['household']
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 14, 8, tzinfo=timezone.utc)
    path = meal_path(home, DAY)
    assert home.put(path, json={'dietary_tags': ['vegetarian'], 'dietary_rule': 'Vegetarian only'}).status_code == 200
    before = home.get(path).json()
    response = home.post(assistant(home) + '/drafts', json={
        'client_key': str(uuid4()), 'message': 'Suggest non veg dishes for dinner',
        'context': {'surface': 'meal', 'meal_date': DAY, 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['status'] == 'clarifying' and 'No eligible non-vegetarian dish' in draft['question']
    assert home.get(path).json() == before
    response = home.post(f'{assistant(home)}/drafts/{draft["id"]}/reply', json={
        'client_key': str(uuid4()), 'version': draft['version'], 'message': 'vegetarian alternative'})
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'preview', response.json()
    assert all('vegetarian' in r['dietary_tags'] for r in response.json()['preview']['meals'][0]['after']['menu'])
    assert home.get(path).json() == before


def test_fake_provider_cannot_satisfy_nonveg_request_with_vegetarian_menu(clients, model):
    home = clients['household']
    recipes = {r['slug']: r['id'] for r in home.get(base(home) + '/recipes').json()}
    path = meal_path(home)
    before = home.get(path).json()
    model.responses.extend([
        {'menu_requests': [{'date_text': '2026-12-05', 'slot': 'dinner', 'dietary_tags': ['non_vegetarian']}]},
        {'menus': [{'date_text': '2026-12-05', 'slot': 'dinner', 'recipe_ids': [recipes['dal-tadka']], 'reason': 'Wrong vegetarian-only response'}]},
    ])
    response = home.post(assistant(home) + '/drafts', json={
        'client_key': str(uuid4()), 'message': 'Suggest non veg dinner',
        'context': {'surface': 'meal', 'meal_date': '2026-12-05', 'slot': 'dinner'}})
    assert response.status_code == 422, response.text
    assert 'does not include the requested non-vegetarian dish' in response.json()['detail']
    assert home.get(path).json() == before
