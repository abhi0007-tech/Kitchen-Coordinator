"""Offline examples handle common requests without pretending to be a live LLM."""
from uuid import uuid4
from decimal import Decimal

import pytest

from app.ai.dependencies import get_ai_model
from app.ai.schemas import Extraction
from app.ai.graph import merge
from app.demo.model import DemoModel
from app.main import app
from test_assistant import assistant, confirm
from test_groceries import base, meal_path


def extract(*messages):
    return DemoModel().complete(Extraction, '', {
        'context': {'meal_date': '2026-12-05', 'slot': 'dinner',
                    'ingredients': ['uncooked rice', 'dry dal', 'paneer', 'milk'],
                    'diners': [{'name': 'Rahul'}]},
        'messages': [{'role': 'user', 'content': m} for m in messages]})


@pytest.mark.parametrize('day', ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday', '2026-12-20'])
def test_named_away_member_for_any_day(day):
    intent = extract(f'Rahul is away {day} dinner')
    assert intent.meals[0].date_text == day.lower()
    assert intent.meals[0].absent_names == ['Rahul']


def test_all_day_absence_and_latest_slot_correction():
    assert {m.slot for m in extract('Rahul is away Monday all day').meals} == {'breakfast', 'lunch', 'dinner'}
    assert extract('Suggest breakfast dishes tomorrow', 'Dinner instead').menu_requests[0].slot == 'dinner'
    intent = merge({'menu_requests': [{'date_text': 'tomorrow', 'slot': 'breakfast', 'dietary_tags': ['vegan']}]},
                   Extraction(menu_requests=[{'date_text': 'tomorrow', 'slot': 'dinner'}]),
                   {'today': '2026-12-03'}, replace_single_target=True)
    assert len(intent['menu_requests']) == 1
    assert intent['menu_requests'][0]['slot'] == 'dinner'
    assert intent['menu_requests'][0]['dietary_tags'] == ['vegan']


def test_latest_guest_count_and_time_replace_old_values():
    intent = extract('Saturday dinner eight guests at 7 pm', 'Make it six extra guests at 7:30 pm')
    assert intent.meals[0].count == 6 and intent.meals[0].count_kind == 'additional'
    assert intent.meals[0].serving_time.isoformat() == '19:30:00'
    assert extract('Suggest vegetarian dinner within 30 minutes').menu_requests[0].available_minutes == 30


@pytest.mark.parametrize('word, tag', [('vegetarian', 'vegetarian'), ('vegan', 'vegan'),
                                      ('dairy-free', 'dairy_free'), ('gluten free', 'gluten_free'), ('nut-free', 'nut_free')])
def test_dietary_instruction_does_not_require_guest_count(word, tag):
    assert tag in extract(f'Make tomorrow dinner {word}').meals[0].dietary_tags
    intent = extract(f'Suggest {word} dishes tomorrow dinner')
    assert intent.meals == [] and tag in intent.menu_requests[0].dietary_tags


@pytest.mark.parametrize('message', ['Skip tomorrow dinner', 'No cooking tomorrow dinner', 'We are eating out tomorrow dinner'])
def test_whole_meal_skip(message):
    assert extract(message).meals[0].skipped


@pytest.mark.parametrize('message, quantity, unit', [
    ('I checked: 500 grams of rice left', '500', 'grams'),
    ('I checked: 0.5 kg of paneer left', '0.5', 'kg'),
    ('Rice order #123 arrived, 200 g', '200', 'g'),
    ('200 g rice arrived from order #123', '200', 'g'),
    ('Rice delivery from order #123 arrived', None, None),
    ('Rice delivery from order #123 arrived at 5 pm', None, None),
])
def test_pantry_quantities_are_not_order_ids(message, quantity, unit):
    obs = extract(message).pantry[0]
    assert obs.quantity == (Decimal(quantity) if quantity is not None else None) and obs.unit == unit


def test_empty_is_a_check_without_unsolicited_menu_change():
    intent = extract('Rice is empty')
    assert intent.pantry[0].kind == 'empty' and intent.menu_requests == []
    assert extract('500 g rice and 200 g dal left').question
    obs = extract('500 rice left', 'grams').pantry[0]
    assert obs.quantity == Decimal('500') and obs.unit == 'grams'
    assert extract('I checked: -5 g rice left').question
    assert extract('500 g container, 300 g rice left').question
    assert extract('I checked 500 g rice').pantry[0].quantity == Decimal('500')


def test_offline_diet_and_skip_preview_persist_to_cook_only_on_confirmation(clients):
    home, cook = clients['household'], clients['cook']
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    path = meal_path(home)
    before = home.get(path).json()
    response = home.post(assistant(home) + '/drafts', json={'client_key': str(uuid4()),
        'message': 'Make dinner vegan', 'context': {'surface': 'meal', 'meal_date': '2026-12-05', 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['status'] == 'preview' and draft['preview']['meals'][0]['after']['dietary_tags'] == ['vegan']
    assert home.get(path).json() == before
    assert confirm(home, draft).status_code == 200
    assert cook.get(path).json()['dietary_tags'] == ['vegan']


def test_offline_empty_check_saves_zero_and_does_not_replace_menu(clients):
    cook = clients['cook']
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    before = cook.get(meal_path(cook)).json()
    response = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()),
        'message': 'Rice is empty', 'context': {'surface': 'pantry', 'meal_date': '2026-12-05', 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['status'] == 'preview', draft
    assert cook.get(base(cook) + '/pantry').json() == []
    assert confirm(cook, draft).status_code == 200
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] == '0'
    assert cook.get(meal_path(cook)).json() == before


def test_cook_meal_screen_routes_measured_catalog_ingredient_to_pantry(clients):
    cook = clients['cook']
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    response = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()),
        'message': 'I checked 0.5 kg paneer', 'context': {'surface': 'meal', 'meal_date': '2026-12-05', 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['status'] == 'preview', draft
    assert draft['steps'] == ['Pantry & Grocery Agent']
    assert confirm(cook, draft).status_code == 200
    pantry = cook.get(base(cook) + '/pantry').json()
    assert len(pantry) == 1 and pantry[0]['ingredient_key'] == 'paneer' and pantry[0]['quantity'] == '500' and pantry[0]['unit'] == 'g'
