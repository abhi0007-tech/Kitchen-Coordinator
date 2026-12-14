"""Response-level regression matrix for common follow-up corrections."""
from decimal import Decimal
from uuid import uuid4

import pytest

from app.ai.dependencies import get_ai_model
from app.ai.graph import merge
from app.ai.schemas import Extraction
from app.demo.model import DemoModel
from app.main import app
from test_assistant import assistant, confirm
from test_demo_use_cases import extract
from test_groceries import meal_path


@pytest.mark.parametrize('message', ['Rahul is back for dinner', 'Rahul is not away dinner', 'Rahul will eat dinner'])
def test_returning_member_is_not_left_absent(message):
    patch = extract('Rahul is away Saturday dinner', message)
    assert patch.meals[0].present_names == ['Rahul']
    intent = merge({'meals': [{'date_text': 'saturday', 'slot': 'dinner', 'absent_names': ['Rahul']}]},
                   patch, {'today': '2026-12-03'})
    assert intent['meals'][0]['absent_names'] == []
    assert intent['meals'][0]['present_names'] == ['Rahul']


@pytest.mark.parametrize('message', ['Do not skip dinner', "Don't skip dinner", 'Resume cooking dinner', 'Unskip dinner'])
def test_reopen_does_not_repeat_old_skip(message):
    intent = extract('Skip Saturday dinner', message)
    assert intent.meals[0].skipped is False


@pytest.mark.parametrize('prior', ['Enough rice for tonight', 'Rice is empty', 'Rice is out of stock'])
def test_new_measurement_replaces_earlier_coverage_or_empty(prior):
    patch = extract(prior, 'Actually I checked 500 g rice left')
    assert patch.pantry[0].kind == 'measured' and patch.pantry[0].quantity == Decimal('500')
    intent = merge({'pantry': [{'kind': 'coverage', 'ingredient': 'rice', 'date_text': 'Saturday', 'slot': 'dinner'}]},
                   patch, {'today': '2026-12-03'})
    assert len(intent['pantry']) == 1 and intent['pantry'][0]['kind'] == 'measured'


@pytest.mark.parametrize('message', ['hello', 'Pay the cook', 'Order groceries online', 'What can you do?'])
def test_unsupported_offline_requests_explain_supported_scope(message):
    intent = extract(message)
    assert intent.question and 'offline demo' in intent.question
    assert not intent.meals and not intent.pantry and not intent.menu_requests


def test_skip_then_reopen_response_confirms_to_both_roles(clients):
    home, cook = clients['household'], clients['cook']
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    path = meal_path(home)
    assert home.put(path, json={'skipped': True}).status_code == 200
    response = home.post(assistant(home) + '/drafts', json={'client_key': str(uuid4()),
        'message': "Don't skip dinner", 'context': {'surface': 'meal', 'meal_date': '2026-12-05', 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['status'] == 'preview' and not draft['preview']['meals'][0]['after']['skipped']
    assert home.get(path).json()['skipped']
    assert confirm(home, draft).status_code == 200
    assert cook.get(path).json()['portions'] == 4 and not cook.get(path).json()['skipped']
