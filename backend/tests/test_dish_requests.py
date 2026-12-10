"""Household choices are requests; only an assigned cook confirms a menu."""
import pytest
from sqlalchemy.orm import Session
from app.ai.weekly import context

DAY = '2026-12-05'


def meal_path(client, slot='breakfast'):
    return f'/api/households/{client.household_id}/meals/{DAY}/{slot}'


def recipes(client):
    return {r['slug']: r['id'] for r in client.get(f'/api/households/{client.household_id}/recipes').json()}


def request(client, ids, slot='breakfast', version=None):
    path = meal_path(client, slot)
    current = client.get(path).json()
    return client.put(path + '/dish-request', json={'recipe_ids': ids, 'expected_version': version or current['version']})


def test_request_persists_without_changing_menu_and_cook_can_accept(clients, database):
    home, cook = clients['household'], clients['cook']
    ids = [recipes(home)['besan-chilla']]
    saved = request(home, ids)
    assert saved.status_code == 200, saved.text
    assert saved.json()['menu'] == []
    assert saved.json()['serving_time'] == '08:00:00'
    assert [r['id'] for r in cook.get(meal_path(cook)).json()['requested_dishes']] == ids
    with Session(database, join_transaction_mode='create_savepoint') as db:
        _, payload, _ = context(db, home.household_id, {'start': DAY, 'region': 'North India', 'diet': 'vegetarian', 'available_minutes': 90})
        target = next(m for m in payload['targets'] if m['date'] == DAY and m['slot'] == 'breakfast')
        assert target['requested_recipe_ids'] == ids
    # Retrying is replacement, and attendance saves preserve the request.
    assert request(home, ids).status_code == 200
    assert home.put(meal_path(home), json={'guest_count': 2}).status_code == 200
    assert [r['id'] for r in home.get(meal_path(home)).json()['requested_dishes']] == ids
    assert home.put(meal_path(home) + '/menu', json={'recipe_ids': ids}).status_code == 403
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': ids}).status_code == 200
    assert cook.get(meal_path(cook)).json()['cooking_tasks']
    assert request(home, []).json()['requested_dishes'] == []
    assert home.get(meal_path(home)).json()['menu']  # Clearing a request preserves the menu.


def test_request_permissions_validation_and_stale_edits(clients):
    home, cook, other = clients['household'], clients['cook'], clients['other']
    ids = recipes(home)
    original = home.get(meal_path(home)).json()
    payload = {'recipe_ids': [ids['besan-chilla']], 'expected_version': original['version']}
    assert cook.put(meal_path(home) + '/dish-request', json=payload).status_code == 403
    assert other.put(meal_path(home) + '/dish-request', json=payload).status_code == 404
    for invalid in [[99999999], [True], [ids['besan-chilla']] * 2]:
        assert request(home, invalid).status_code == 422
    assert request(home, [ids['besan-chilla']]).status_code == 200
    assert request(home, [ids['vegetable-poha']], version=original['version']).status_code == 409
    assert home.put(meal_path(home, 'dinner'), json={'dietary_rule': 'Vegetarian', 'is_party': True}).status_code == 200
    rejected = request(home, [ids['chicken-curry']], slot='dinner')
    assert rejected.status_code == 422 and 'Chicken curry' in rejected.text
    assert home.get(meal_path(home, 'dinner')).json()['requested_dishes'] == []
    home.put(meal_path(home), json={'skipped': True})
    assert request(home, [ids['besan-chilla']]).status_code == 409


@pytest.mark.parametrize('slot,clock', [('breakfast', '08:00:00'), ('lunch', '13:00:00'), ('dinner', '19:00:00')])
def test_defaults_on_unsaved_and_saved_meals_preserve_explicit_times(clients, slot, clock):
    home = clients['household']
    path = meal_path(home, slot)
    assert home.get(path).json()['serving_time'] == clock
    assert home.put(path, json={'is_party': True}).json()['serving_time'] == clock
    assert home.put(path, json={'serving_time': '09:30'}).json()['serving_time'] == '09:30:00'
    assert home.put(path, json={'guest_count': 1}).json()['serving_time'] == '09:30:00'
