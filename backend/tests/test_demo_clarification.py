"""Regression for the offline assistant losing an everyday guest request."""
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.ai.dependencies import get_ai_model
from app.ai.graph import merge
from app.ai.schemas import Extraction
from app.core.clock import current_time
from app.demo.model import DemoModel
from app.main import app
from test_groceries import FRIDAY, meal_path
from test_assistant import assistant, confirm


MESSAGE = 'Tomorrow 4 more Guests , And 2 vegetarian and 2 non vegetarian'


@pytest.mark.parametrize('phrase', ['4 more guests', 'four additional guests', '4 extra guests', '4 more people'])
def test_demo_extracts_additional_guests_without_guessing_meal(phrase):
    result = DemoModel().complete(Extraction, '', {
        'context': {}, 'messages': [{'role': 'user', 'content': f'Tomorrow {phrase}'}]})
    assert result.meals[0].count == 4
    assert result.meals[0].count_kind == 'additional'
    assert result.meals[0].slot is None


@pytest.mark.parametrize('diet', ['non vegetarian', 'non-vegetarian', 'nonvegetarian', 'non vegetarian only'])
def test_nonvegetarian_is_not_vegetarian_only(diet):
    result = DemoModel().complete(Extraction, '', {
        'context': {}, 'messages': [{'role': 'user', 'content': f'4 guests tomorrow dinner, {diet}'}]})
    assert result.meals[0].dietary_tags is None


def test_slot_answer_retains_previous_draft_fields():
    result = merge({'meals': [{'date_text': 'tomorrow', 'count': 4, 'count_kind': 'additional'}]},
                   Extraction(meals=[{'date_text': '2026-12-04', 'slot': 'lunch'}]),
                   {'today': '2026-12-03'})
    assert len(result['meals']) == 1
    assert result['meals'][0]['count'] == 4
    assert result['meals'][0]['slot'] == 'lunch'


@pytest.mark.parametrize('answer, tags', [('guests only', []), ('vegetarian only', ['vegetarian'])])
def test_actual_demo_request_clarifies_then_previews_without_saving(clients, answer, tags):
    home = clients['household']
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 3, 8, tzinfo=timezone.utc)
    response = home.post(assistant(home) + '/drafts', json={
        'client_key': str(uuid4()), 'message': MESSAGE,
        'context': {'surface': 'calendar', 'meal_date': '2026-12-03', 'slot': None}})
    assert response.status_code == 201, response.text
    draft = response.json()

    def reply(text):
        result = home.post(f'{assistant(home)}/drafts/{draft["id"]}/reply', json={
            'client_key': str(uuid4()), 'version': draft['version'], 'message': text})
        assert result.status_code == 200, result.text
        return result.json()

    assert draft['status'] == 'clarifying' and 'Which meal on 2026-12-04' in draft['question']
    draft = reply('None')
    assert 'breakfast, lunch, or dinner' in draft['question']
    draft = reply('dinner')
    assert 'Separate vegetarian and non-vegetarian portions' in draft['question']
    assert draft['intent']['meals'][0]['count'] == 4
    assert len(draft['intent']['meals']) == 1
    draft = reply(answer)
    assert draft['status'] == 'preview', draft
    after = draft['preview']['meals'][0]['after']
    assert after['portions'] == 8 and after['guest_count'] == 4
    assert after['dietary_tags'] == tags
    assert home.get(meal_path(home, FRIDAY)).json()['portions'] == 4
    assert confirm(home, draft).status_code == 200
    assert confirm(home, draft).status_code == 200
    assert clients['cook'].get(meal_path(home, FRIDAY)).json()['portions'] == 8
    assert home.get(meal_path(home, FRIDAY, 'lunch')).json()['portions'] == 4
