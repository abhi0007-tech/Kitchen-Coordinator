"""All AI entry points validate provider data before domain services use it."""
from uuid import uuid4

import pytest

from app.ai.dependencies import get_ai_model
from app.main import app
from test_assistant import assistant
from test_groceries import base, meal_path


@pytest.mark.parametrize('surface', ['assistant', 'ideas', 'weekly'])
def test_invalid_raw_provider_output_leaves_kitchen_unchanged(clients, surface):
    home = clients['household']
    class BadModel:
        mode = 'stub'
        def complete(self, *args):
            return {'unexpected_private_field': 'invalid dummy output'}
    app.dependency_overrides[get_ai_model] = lambda: BadModel()
    before = home.get(meal_path(home)).json()
    if surface == 'assistant':
        path, data = assistant(home) + '/drafts', {'client_key': str(uuid4()), 'message': 'Suggest dinner',
            'context': {'surface': 'meal', 'meal_date': '2026-12-05', 'slot': 'dinner'}}
    elif surface == 'weekly':
        path, data = base(home) + '/weekly-plan/drafts', {'client_key': str(uuid4()), 'start': '2026-11-30'}
    else:
        path, data = meal_path(home) + '/ideas', {}
    response = home.post(path, json=data)
    assert response.status_code == 503, response.text
    assert 'private_field' not in response.text
    assert home.get(meal_path(home)).json() == before
    assert home.get(assistant(home) + '/drafts').json() == []


def test_valid_raw_dish_ideas_are_validated_and_read_only(clients):
    home = clients['household']
    class RawModel:
        mode = 'stub'
        def complete(self, schema, instructions, payload):
            return {'choices': [{'recipe_id': r['id'], 'reason': 'Guaranteed organic seasonal ingredients in stock.'}
                                for r in payload['planning']['meals'][0]['candidates'][:3]]}
    app.dependency_overrides[get_ai_model] = lambda: RawModel()
    before = home.get(meal_path(home)).json()
    result = home.post(meal_path(home) + '/ideas', json={})
    assert result.status_code == 200 and len(result.json()['choices']) == 3
    from app.ai.prompts import GROUNDED_REASON
    assert all(c['reason'] == GROUNDED_REASON for c in result.json()['choices'])
    assert home.get(meal_path(home)).json() == before


@pytest.mark.parametrize('surface', ['assistant', 'ideas', 'weekly'])
def test_rate_limit_message_reaches_each_entry_point(clients, surface):
    from app.integrations.llm import ModelUnavailable
    home = clients['household']
    class LimitedModel:
        mode = 'stub'
        def complete(self, *args):
            raise ModelUnavailable('The AI provider is rate-limited. Retry later; manual dish selection is available.')
    app.dependency_overrides[get_ai_model] = LimitedModel
    before = home.get(meal_path(home)).json()
    if surface == 'assistant':
        path, data = assistant(home) + '/drafts', {'client_key': str(uuid4()), 'message': 'Suggest dinner',
            'context': {'surface': 'meal', 'meal_date': '2026-12-05', 'slot': 'dinner'}}
    elif surface == 'weekly':
        path, data = base(home) + '/weekly-plan/drafts', {'client_key': str(uuid4()), 'start': '2026-11-30'}
    else:
        path, data = meal_path(home) + '/ideas', {}
    response = home.post(path, json=data)
    assert response.status_code == 503 and 'rate-limited' in response.text
    assert home.get(meal_path(home)).json() == before
