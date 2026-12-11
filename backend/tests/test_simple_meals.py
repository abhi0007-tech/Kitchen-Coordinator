"""The MVP uses household-confirmed menus and an idempotent prepared action."""
from datetime import datetime, timezone
from uuid import uuid4

from app.core.clock import current_time
from app.main import app
from test_dish_requests import meal_path, recipes


def choose(home, ids, slot='breakfast', version=None):
    path = meal_path(home, slot)
    return home.post(path + '/selection', json={'recipe_ids': ids,
        'expected_version': version or home.get(path).json()['version']})


def test_household_confirms_menu_and_notifies_cook_once(clients):
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 3, tzinfo=timezone.utc)
    home, cook, other = (clients[k] for k in ['household', 'cook', 'other'])
    ids = [recipes(home)['vegetable-poha']]
    original = home.get(meal_path(home)).json()
    result = choose(home, ids)
    assert result.status_code == 200, result.text
    assert [r['id'] for r in result.json()['menu']] == ids
    assert choose(home, ids, version=original['version']).json() == result.json()
    inbox = cook.get(f'/api/households/{home.household_id}/dish-requests').json()
    assert inbox['unread_count'] == 1 and inbox['items'][0]['menu_matches_request']
    assert choose(cook, ids).status_code == 403
    assert other.post(meal_path(home) + '/selection', json={'recipe_ids': ids, 'expected_version': original['version']}).status_code == 404
    assert home.put(meal_path(home), json={'guest_count': 2}).status_code == 200
    assert choose(home, [recipes(home)['besan-chilla']], version=result.json()['version']).status_code == 409


def test_confirmation_obeys_hard_rules_and_does_not_approve_spending(clients):
    home, cook = clients['household'], clients['cook']
    path = meal_path(home, 'dinner')
    home.put(path, json={'guest_count': 8, 'is_party': True, 'dietary_tags': ['vegetarian']})
    ids = recipes(home)
    assert choose(home, [ids['chicken-curry']], 'dinner').status_code == 422
    saved = choose(home, [ids['dal-tadka'], ids['jeera-rice']], 'dinner')
    assert saved.status_code == 200 and saved.json()['portions'] == 12
    assert cook.get(path + '/party').json()['status'] == 'needs_review'
    assert choose(home, [ids['jeera-rice']], 'breakfast').status_code == 422


def test_prepared_uses_scaled_usage_once_and_keeps_unknown_stock_unknown(clients):
    home, cook = clients['household'], clients['cook']
    path = meal_path(home, 'dinner')
    choose(home, [recipes(home)['jeera-rice']], 'dinner')
    pantry = f'/api/households/{home.household_id}/pantry'
    cook.put(pantry, json={'ingredient': 'rice', 'unit': 'g', 'state': 'confirmed', 'quantity': '500'})
    cook.put(pantry, json={'ingredient': 'cumin', 'unit': 'g', 'state': 'confirmed', 'quantity': '1'})
    data = {'client_key': str(uuid4()), 'expected_version': cook.get(path).json()['version']}
    assert home.post(path + '/prepared', json=data).status_code == 403
    result = cook.post(path + '/prepared', json=data)
    assert result.status_code == 200, result.text
    assert cook.post(path + '/prepared', json=data).json() == result.json()
    assert cook.post(path + '/prepared', json={**data, 'client_key': str(uuid4())}).json() == result.json()
    balances = {r['ingredient_key']: r for r in cook.get(pantry).json()}
    assert balances['uncooked rice']['quantity'] == '200'
    assert balances['cumin']['state'] == 'needs_check' and balances['cumin']['quantity'] is None
    assert 'water' not in balances
    assert home.get(path).json()['completed_at']
    groceries = cook.get(f'/api/households/{home.household_id}/groceries?start=2026-12-05&end=2026-12-05').json()
    assert groceries['items'] == []


def test_prepared_rejects_changed_or_skipped_plan(clients):
    home, cook = clients['household'], clients['cook']
    choose(home, [recipes(home)['vegetable-poha']])
    path = meal_path(home)
    old = home.get(path).json()
    home.put(path, json={'guest_count': 1})
    assert cook.post(path + '/prepared', json={'client_key': str(uuid4()), 'expected_version': old['version']}).status_code == 409
    home.put(path, json={'skipped': True})
    assert cook.post(path + '/prepared', json={'client_key': str(uuid4()), 'expected_version': home.get(path).json()['version']}).status_code == 422
