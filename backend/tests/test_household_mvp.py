"""Household defaults and meal ideas reuse server permissions and diet checks."""
from app.ai.dependencies import get_ai_model
from app.demo.model import DemoModel
from app.main import app
from test_groceries import base, meal_path
from copy import deepcopy


def test_settings_are_private_versioned_and_used_by_calendar(clients):
    home, cook, other = [clients[key] for key in ('household', 'cook', 'other')]
    path = base(home) + '/settings'
    current = home.get(path).json()
    assert len(current['members']) == 4 and len(current['cooks']) == 1
    assert 'email' not in str(current['cooks'])
    data = {'expected_version': current['version'], 'meal_times': {
        'breakfast': '08:30', 'lunch': '13:00', 'dinner': '19:00'}, 'grocery_purchaser': 'household'}
    assert cook.put(path, json=data).status_code == 403
    assert other.get(path).status_code == 404
    assert other.put(path, json=data).status_code == 404
    result = home.put(path, json=data)
    assert result.status_code == 200, result.text
    assert home.get(meal_path(home, slot='breakfast')).json()['serving_time'] == '08:30:00'
    assert home.put(path, json=data).status_code == 200
    assert home.put(path, json={**data, 'grocery_purchaser': 'cook'}).status_code == 409
    assert home.put(path, json={**data, 'meal_times': {'breakfast': 'bad'}}).status_code == 422


def test_three_ideas_are_eligible_read_only_and_private(clients):
    home = clients['household']
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    path = meal_path(home)
    assert home.put(path, json={'guest_count': 8, 'dietary_rule': 'Vegetarian', 'dietary_tags': ['vegetarian']}).status_code == 200
    before = home.get(path).json()
    result = home.post(path + '/ideas', json={})
    assert result.status_code == 200, result.text
    assert len(result.json()['choices']) == 3
    assert all('vegetarian' in c['recipe']['dietary_tags'] for c in result.json()['choices'])
    assert home.get(path).json() == before
    assert clients['other'].post(path + '/ideas', json={}).status_code == 404
    breakfast = home.post(meal_path(home, slot='breakfast') + '/ideas', json={})
    assert breakfast.status_code == 200
    assert all('breakfast' in c['recipe']['meal_slots'] for c in breakfast.json()['choices'])


def test_failed_or_invalid_ideas_keep_manual_selection_usable(clients):
    home = clients['household']
    class InvalidModel:
        mode = 'demo'
        def complete(self, schema, *args):
            return schema(choices=[{'recipe_id': 999999, 'reason': 'Invalid test ID'}])
    app.dependency_overrides[get_ai_model] = lambda: InvalidModel()
    path = meal_path(home)
    before = home.get(path).json()
    assert home.post(path + '/ideas', json={}).status_code == 503
    assert home.get(path).json() == before
    recipes = home.get(base(home) + '/recipes').json()
    recipe = next(r for r in recipes if r['slug'] == 'dal-tadka')
    assert home.post(path + '/selection', json={'recipe_ids': [recipe['id']], 'expected_version': before['version']}).status_code == 200


def test_ideas_include_recent_meals_and_season_without_other_household_data(clients):
    home, cook = clients['household'], clients['cook']
    recipes = {r['slug']: r for r in home.get(base(home) + '/recipes').json()}
    previous = base(cook) + '/meals/2026-12-04/breakfast'
    assert cook.put(previous + '/menu', json={'recipe_ids': [recipes['vegetable-poha']['id']]}).status_code == 200

    class CapturingModel(DemoModel):
        payload = None
        def complete(self, schema, instructions, payload):
            self.payload = deepcopy(payload)
            assert 'recent_menus' in instructions and 'advisory' in instructions
            return super().complete(schema, instructions, payload)

    model = CapturingModel()
    app.dependency_overrides[get_ai_model] = lambda: model
    path = meal_path(home, slot='breakfast')
    before = home.get(path).json()
    result = home.post(path + '/ideas', json={})
    assert result.status_code == 200, result.text
    context = model.payload['planning']['meals'][0]
    assert len(context['candidates']) == 12
    assert all('breakfast' in r['meal_slots'] for r in context['candidates'])
    assert context['guide']['season'] == 'winter'
    assert context['recent_menus'][0]['dishes'] == ['Vegetable poha']
    assert context['candidates'][0]['slug'] != 'vegetable-poha'
    assert all('id' not in p for p in context['attending_members'])
    assert not {'orders', 'email', 'password', 'household_id'} & context.keys()
    assert home.get(path).json() == before


def test_ideas_reject_incomplete_alternatives_and_respect_dairy_restriction(clients):
    home = clients['household']
    path = meal_path(home, slot='breakfast')
    assert home.put(path, json={'dietary_tags': ['dairy_free', 'vegetarian']}).status_code == 200
    class CheckingModel(DemoModel):
        def complete(self, schema, instructions, payload):
            candidates = payload['planning']['meals'][0]['candidates']
            assert all('dairy_free' in r['dietary_tags'] for r in candidates)
            assert not {'paneer-bhurji', 'oats-porridge'} & {r['slug'] for r in candidates}
            return schema(choices=[{'recipe_id': candidates[0]['id'], 'reason': 'Only one'}])
    app.dependency_overrides[get_ai_model] = lambda: CheckingModel()
    before = home.get(path).json()
    assert home.post(path + '/ideas', json={}).status_code == 503
    assert home.get(path).json() == before
