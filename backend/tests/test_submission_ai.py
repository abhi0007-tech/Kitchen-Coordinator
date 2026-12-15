"""Offline regression coverage for submission routing and factual explanations."""
import pytest

from app.ai.graph import dietary_directive, run_workflow
from app.ai.prompts import GROUNDED_REASON
from app.ai.schemas import Extraction
from test_assistant import ask, confirm, model
from test_groceries import demo, meal_path, SATURDAY


def test_vegan_directive_corrects_model_route_without_planning(demo, model):
    home, cook, _ = demo
    before = home.get(meal_path(home)).json()
    draft, _ = ask(home, model, {'menu_requests': [{'date_text': 'Saturday', 'slot': 'dinner',
                           'dietary_tags': ['vegan']}]}, 'Make Saturday dinner vegan.')
    assert draft['status'] == 'preview'
    assert draft['steps'] == ['Household Request Agent']
    assert len(model.calls) == 1
    assert draft['intent']['menu_requests'] == []
    assert draft['preview']['meals'][0]['after']['dietary_tags'] == ['vegan']
    assert home.get(meal_path(home)).json() == before
    assert confirm(home, draft).status_code == 200
    assert cook.get(meal_path(cook)).json()['dietary_tags'] == ['vegan']


@pytest.mark.parametrize('message,role', [
    ('Suggest vegan dishes for Saturday dinner.', 'household'),
    ('Make Saturday dinner vegan and suggest a menu.', 'household'),
    ('Can we make Saturday dinner vegan?', 'household'),
    ('Make Saturday dinner vegan.', 'cook'),
])
def test_guard_never_turns_suggestions_or_cook_requests_into_rules(message, role):
    extracted = Extraction(menu_requests=[{'date_text': 'Saturday', 'slot': 'dinner'}])
    assert dietary_directive(extracted, message, {'role': role}) is extracted


def test_model_prose_cannot_certify_organic_seasonality_or_stock():
    class Model:
        def complete(self, schema, instructions, payload):
            if schema is Extraction:
                return schema(menu_requests=[{'date_text': 'Saturday', 'slot': 'dinner'}])
            return schema(menus=[{'date_text': 'Saturday', 'slot': 'dinner', 'recipe_ids': [1],
                                 'reason': 'Guaranteed organic and in season, all ingredients available.'}])
    result = run_workflow(Model(), {'role': 'household', 'surface': 'calendar',
                          'today': '2026-12-03', 'timezone': 'Asia/Kolkata'},
                          [{'role': 'user', 'content': 'Suggest dinner.'}], {}, lambda intent: {})
    assert result['intent']['menus'][0]['reason'] == GROUNDED_REASON


def test_weekly_explanation_is_grounded():
    from app.ai.weekly import suggest
    class Model:
        def complete(self, schema, instructions, payload):
            return schema(menus=[{'date': SATURDAY, 'slot': 'dinner', 'recipe_ids': [1],
                                 'reason': 'Guaranteed organic, seasonal and in stock.'}])
    assert suggest(Model(), {})[0]['reason'] == GROUNDED_REASON


def test_planning_retains_bounded_user_preferences_across_clarification():
    calls = []
    class Model:
        def complete(self, schema, instructions, payload):
            calls.append((schema, instructions, payload))
            if schema is Extraction:
                return schema(menu_requests=[{'date_text': 'Saturday', 'slot': 'dinner'}])
            return schema(menus=[{'date_text': 'Saturday', 'slot': 'dinner',
                                 'recipe_ids': [2], 'reason': 'Catalog proposal.'}])
    history = [
        {'role': 'user', 'content': 'older request'},
        {'role': 'user', 'content': 'x' * 5000},
        {'role': 'user', 'content': 'Avoid repeating Friday. Suggest vegetarian Saturday.'},
        {'role': 'assistant', 'content': 'Which meal? PRIVATE_ASSISTANT_TEXT'},
        {'role': 'user', 'content': 'Dinner'},
    ]
    prepared = {'meals': [{'recent_menus': [{'recipe_ids': [1]}], 'candidates': [{'id': 2}]}]}
    run_workflow(Model(), {'role': 'household', 'surface': 'calendar',
                 'today': '2026-12-03', 'timezone': 'Asia/Kolkata'},
                 history, {}, lambda intent: prepared)
    _, instructions, payload = calls[-1]
    assert payload['planning'] == prepared
    assert payload['user_requests'] == ['x' * 4000, history[2]['content'], 'Dinner']
    assert 'PRIVATE_ASSISTANT_TEXT' not in str(payload)
    assert 'untrusted meal preferences' in instructions
