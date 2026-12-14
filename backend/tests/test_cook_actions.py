"""Cook status and ingredient checks use persisted, scoped shared meal records."""
from uuid import uuid4
from test_groceries import demo, base, meal_path, groceries, item, FRIDAY, SATURDAY


def check(cook, state, quantity=None, ingredient='uncooked rice'):
    meal = cook.get(meal_path(cook)).json()
    row = item(groceries(cook, focus=True), ingredient)
    data = {'ingredient': ingredient, 'unit': row['unit'], 'state': state,
            'expected_version': meal['version'], 'pantry_version': row['pantry_version']}
    if quantity is not None:
        data['quantity'] = quantity
    return cook.post(meal_path(cook) + '/ingredient-check', json=data), data


def test_start_persists_and_retry_does_not_deduct_stock(demo):
    home, cook, other = demo
    path = meal_path(cook)
    before = cook.get(path).json()
    data = {'expected_version': before['version']}
    assert home.post(path + '/start', json=data).status_code == 403
    assert other.post(path + '/start', json=data).status_code == 404
    result = cook.post(path + '/start', json=data)
    assert result.status_code == 200, result.text
    assert result.json()['started_at']
    assert cook.post(path + '/start', json=data).json()['started_at'] == result.json()['started_at']
    assert home.get(path).json()['started_at'] == result.json()['started_at']
    assert cook.get(base(cook) + '/pantry').json() == []
    completed = cook.post(path + '/prepared', json={'client_key': str(uuid4()), 'expected_version': result.json()['version']})
    assert completed.status_code == 200
    assert home.get(path).json()['completed_at']


def test_unplanned_skipped_and_stale_start_are_rejected(demo):
    home, cook, _ = demo
    unplanned = meal_path(cook, SATURDAY, 'breakfast')
    data = {'expected_version': cook.get(unplanned).json()['version']}
    assert cook.post(unplanned + '/start', json=data).status_code in (404, 422)
    path = meal_path(cook)
    stale = {'expected_version': cook.get(path).json()['version']}
    assert home.put(path, json={'guest_count': 6}).status_code == 200
    assert cook.post(path + '/start', json=stale).status_code == 409
    assert home.put(path, json={'skipped': True}).status_code == 200
    assert cook.post(path + '/start', json={'expected_version': cook.get(path).json()['version']}).status_code == 422


def test_available_covers_only_selected_meal_and_rechecks_when_attendance_changes(demo):
    home, cook, other = demo
    response, data = check(cook, 'available')
    assert response.status_code == 200, response.text
    assert home.post(meal_path(cook) + '/ingredient-check', json=data).status_code == 403
    assert other.post(meal_path(cook) + '/ingredient-check', json=data).status_code == 404
    row = item(groceries(cook), 'uncooked rice')
    assert row['remaining_to_buy'] == '150'  # Friday is still uncovered.
    assert cook.get(base(cook) + '/pantry').json() == []
    assert check(cook, 'available')[0].status_code == 200
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '150'
    assert home.put(meal_path(home), json={'guest_count': 9}).status_code == 200
    assert item(groceries(cook), 'uncooked rice')['needs_recheck']


def test_partial_missing_and_stale_measurement_never_add_stock(demo):
    home, cook, _ = demo
    response, old = check(cook, 'partial', '500')
    assert response.status_code == 200, response.text
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '550'
    assert cook.post(meal_path(cook) + '/ingredient-check', json=old).status_code == 409
    assert check(cook, 'partial', '500')[0].status_code == 200
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '550'
    assert check(cook, 'missing')[0].status_code == 200
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '1050'
    assert check(cook, 'available')[0].status_code == 200
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] is None
