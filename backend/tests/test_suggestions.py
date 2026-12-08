"""Fake-provider suggestions, restricted prompts and current backend validation."""

import json
from uuid import uuid4

from app.ai.schemas import MenuOutput
from test_assistant import assistant, confirm, model
from test_groceries import base, demo, meal_path, SATURDAY


def suggest(cook, model, selected, **request):
    model.responses.extend([
        {'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner', **request}]},
        {'menus': [{'date_text': SATURDAY, 'slot': 'dinner', 'recipe_ids': selected, 'reason': 'Fits the filtered catalog.'}]},
    ])
    return cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()),
        'message': 'Suggest vegetarian dishes for Saturday dinner.',
        'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}})


def test_vegetarian_ids_minimal_planning_context_and_no_request_side_effects(demo, model):
    home, cook, _ = demo
    recipes = {r['slug']: r['id'] for r in cook.get(base(cook) + '/recipes').json()}
    before_meal = home.get(meal_path(home)).json()
    before_pantry = cook.get(base(cook) + '/pantry').json()
    before_purchases = cook.get(base(cook) + '/purchases').json()
    response = suggest(cook, model, [recipes['dal-tadka'], recipes['jeera-rice']])
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['status'] == 'preview'
    schema, instructions, payload = model.calls[-1]
    assert schema is MenuOutput
    assert set(payload) == {'context', 'planning'}
    assert payload['context'] == {'timezone': 'Asia/Kolkata'}
    meal = payload['planning']['meals'][0]
    assert meal['portions'] == 12
    assert all('vegetarian' in r['dietary_tags'] for r in meal['candidates'])
    assert recipes['chicken-curry'] not in {r['id'] for r in meal['candidates']}
    assert 'untrusted' in instructions and 'recipe_ids' in instructions
    assert not {'messages', 'previous_intent', 'signed_in_name', 'orders'} & payload.keys()
    assert not {'id', 'household_id', 'client_key', 'checked_at', 'version'} & set().union(*(r.keys() for r in meal['pantry']))
    assert home.get(meal_path(home)).json() == before_meal
    assert cook.get(base(cook) + '/pantry').json() == before_pantry
    assert cook.get(base(cook) + '/purchases').json() == before_purchases
    assert draft['preview']['meals'][0]['after']['menu'][0]['ingredients'][0]['quantity'] == '600'
    assert confirm(cook, draft).status_code == 200


def test_no_eligible_recipe_skips_planning_provider_and_keeps_manual_selection(demo, model):
    _, cook, _ = demo
    before = cook.get(meal_path(cook)).json()
    response = suggest(cook, model, [999999], available_minutes=1)
    assert response.status_code == 201
    assert response.json()['status'] == 'clarifying'
    assert 'No eligible catalog dish' in response.json()['question']
    assert len(model.calls) == 1
    assert cook.get(meal_path(cook)).json() == before
    assert cook.get(base(cook) + '/recipes').status_code == 200


def test_invalid_recipe_id_is_rejected_without_changes(demo, model):
    _, cook, _ = demo
    before = cook.get(meal_path(cook)).json()
    response = suggest(cook, model, [999999])
    assert response.status_code == 422 and 'recipe ID' in response.json()['detail']
    assert cook.get(meal_path(cook)).json() == before


def test_headcount_changed_after_suggestion_requires_recalculated_review(demo, model):
    home, cook, _ = demo
    recipe = next(r['id'] for r in cook.get(base(cook) + '/recipes').json() if r['slug'] == 'jeera-rice')
    response = suggest(cook, model, [recipe])
    assert response.status_code == 201, response.text
    draft = response.json()
    before = home.get(meal_path(home)).json()
    assert home.put(meal_path(home), json={'guest_count': 6, 'is_party': True, 'serving_time': '19:00',
        'dietary_rule': 'Vegetarian', 'expected_version': before['version']}).status_code == 200
    stale = confirm(cook, draft)
    assert stale.status_code == 409
    current = stale.json()['detail']['current']
    assert current['status'] == 'preview' and current['version'] != draft['version']
    meal = current['preview']['meals'][0]['after']
    assert meal['portions'] == 10 and meal['menu'][0]['ingredients'][0]['quantity'] == '750'
    assert confirm(cook, current).status_code == 200
    assert home.get(meal_path(home)).json()['portions'] == 10


def test_stale_explicit_serving_request_shows_current_headcount(demo, model):
    home, cook, _ = demo
    recipe = next(r['id'] for r in cook.get(base(cook) + '/recipes').json() if r['slug'] == 'jeera-rice')
    response = suggest(cook, model, [recipe], desired_servings=12)
    assert response.status_code == 201
    draft = response.json()
    assert home.put(meal_path(home), json={'guest_count': 6, 'serving_time': '19:00', 'dietary_rule': 'Vegetarian'}).status_code == 200
    stale = confirm(cook, draft)
    assert stale.status_code == 409
    preview = stale.json()['detail']['current']['preview']
    assert preview['current_meals'][0]['portions'] == 10
    assert '10 diners' in preview['question']


def test_context_allowlist_omits_unrelated_data_and_extra_record_fields():
    from app.ai.context import planning_context
    meal = {'meal_date': SATURDAY, 'slot': 'dinner', 'portions': 12,
            'rules': [{'category': 'dietary', 'strictness': 'required', 'description': 'Vegetarian',
                       'invitation_token': 'DO_NOT_SEND_TOKEN'}], 'previous_conflicts': [],
            'candidates': [{'id': 1, 'slug': 'rice', 'name': 'Rice', 'dietary_tags': ['vegetarian'],
                            'description': 'DO_NOT_SEND_DESCRIPTION', 'total_minutes': 25,
                            'ingredients': [{'name': 'Rice', 'unit': 'g', 'quantity': '200'}]}]}
    payload = planning_context([meal], [{'ingredient_key': 'unrelated', 'unit': 'g', 'quantity': '99', 'state': 'confirmed'}])
    assert 'DO_NOT_SEND' not in json.dumps(payload)
    assert payload['meals'][0]['pantry'] == []
