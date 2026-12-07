"""Phase 5 transactions against PostgreSQL, with fixed demo dates and local weeks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.main import app
from app.features.households.models import Household, Membership, User
from app.features.groceries.models import Purchase, ExternalOrderLine
from app.features.pantry.models import PantryBalance
from app.core.clock import current_time
from app.features.groceries.purchasing_routes import record_purchase, receive
from app.features.groceries.purchasing_schemas import ReceiptInput
from test_groceries import demo, base, meal_path, groceries, item, pantry, order, order_data, FRIDAY, SATURDAY

NOW = datetime(2026, 12, 5, 10, tzinfo=timezone.utc)


def limits(home, per='1000', weekly='5000'):
    response = home.put(base(home) + '/spending', json={'per_order_limit': per, 'weekly_limit': weekly})
    assert response.status_code == 200, response.text


def propose(cook, cost='100', meal_id=None, **changes):
    payload = {'client_key': str(uuid4()), 'meal_id': meal_id, 'lines': [{
        'ingredient': 'rice', 'quantity': '300', 'unit': 'g', 'actual_cost': cost,
        'expected_arrival': '2026-12-05T17:00', **changes}]}
    response = cook.post(base(cook) + '/purchases', json=payload)
    assert response.status_code == 201, response.text
    return response.json(), payload


def record(cook, purchase):
    return cook.post(f'{base(cook)}/purchases/{purchase["id"]}/record', json={})


def approve_party(home, cook):
    needs = cook.get(meal_path(cook) + '/party').json()['additional_groceries']
    estimates = [{'ingredient': row['ingredient_key'], 'unit': row['unit'], 'quantity': row['remaining_to_buy'],
                  'estimated_cost': '1800' if row['ingredient_key'] == 'uncooked rice' else '0'} for row in needs]
    response = cook.put(meal_path(cook) + '/party', json={'budget': '3000', 'estimates': estimates})
    assert response.status_code == 200, response.text
    response = cook.post(meal_path(cook) + '/party/submit', json={})
    assert response.status_code == 200, response.text
    state = response.json()
    assert state['estimated_cost'] == '1800.00' and state['snapshot']['portions'] == 12
    response = home.post(meal_path(home) + '/party/review', json={'version': state['version'], 'decision': 'approved'})
    assert response.status_code == 200, response.text
    assert response.json()['review']['approved_amount'] == '1800.00'
    return state


def receipt(client, order_id, quantity='200', **changes):
    payload = {'client_key': str(uuid4()), 'quantity': quantity, 'remainder': 'expected', **changes}
    return client.post(f'{base(client)}/orders/{order_id}/receipts', json=payload), payload


def test_party_approval_stale_screen_and_preserved_purchase(demo):
    home, cook, _ = demo
    limits(home, '2000', '5000')
    old = approve_party(home, cook)
    purchase, _ = propose(cook, '100', old['meal_id'])
    assert record(cook, purchase).status_code == 200
    assert home.put(meal_path(home), json={'guest_count': 12, 'is_party': True, 'serving_time': '19:00', 'dietary_rule': 'Vegetarian'}).status_code == 200
    state = home.get(meal_path(home) + '/party').json()
    assert state['snapshot']['portions'] == 16 and state['status'] == 'needs_review'
    assert 'portions' in state['changes'] and state['committed_cost'] == '100.00'
    stale = home.post(meal_path(home) + '/party/review', json={'version': old['version'], 'decision': 'approved'})
    assert stale.status_code == 409 and stale.json()['detail']['current']['version'] == state['version']
    blocked, _ = propose(cook, '100', state['meal_id'])
    assert record(cook, blocked).status_code == 409
    assert len(cook.get(base(cook) + '/orders').json()) == 1
    assert cook.get(base(cook) + '/purchases').json() == home.get(base(home) + '/purchases').json()


def test_missing_prices_change_request_and_revised_estimate(demo):
    home, cook, _ = demo
    response = cook.put(meal_path(cook) + '/party', json={'budget': '3000', 'estimates': []})
    assert response.status_code == 200 and response.json()['missing_prices']
    submitted = cook.post(meal_path(cook) + '/party/submit', json={}).json()
    response = home.post(meal_path(home) + '/party/review', json={'version': submitted['version'], 'decision': 'approved'})
    assert response.status_code == 422
    response = home.post(meal_path(home) + '/party/review', json={'version': submitted['version'], 'decision': 'changes_requested', 'note': 'Please price the groceries.'})
    assert response.status_code == 200
    assert cook.post(meal_path(cook) + '/party/submit', json={}).status_code == 409
    state = approve_party(home, cook)
    assert state['version'] != submitted['version']
    assert len(home.get(meal_path(home) + '/party').json()['history']) == 2


def test_routine_limits_committed_week_and_exact_cost_retry(demo):
    home, cook, _ = demo
    app.dependency_overrides[current_time] = lambda: NOW
    limits(home, '1000', '1500')
    first, payload = propose(cook, '900.10')
    assert not first['approval_required']
    assert cook.post(base(cook) + '/purchases', json=payload).json()['id'] == first['id']
    assert record(cook, first).status_code == 200
    assert record(cook, first).status_code == 200
    large, _ = propose(cook, '1000.01')
    assert any('Per-order' in r for r in large['approval_required'])
    assert record(cook, large).status_code == 409
    crossing, _ = propose(cook, '600')
    assert any('Weekly' in r for r in crossing['approval_required'])
    assert record(cook, crossing).status_code == 409
    assert home.post(f'{base(home)}/purchases/{crossing["id"]}/approve', json={'version': crossing['version']}).status_code == 200
    assert record(cook, crossing).status_code == 200
    assert home.get(base(home) + '/spending').json()['committed_this_week'] == '1500.10'
    assert len(home.get(base(home) + '/orders').json()) == 2
    assert cook.post(base(cook) + '/purchases', json={**payload, 'lines': [{**payload['lines'][0], 'actual_cost': '1'}]}).status_code == 409


def test_party_approved_amount_remaining_budget(demo):
    home, cook, _ = demo
    limits(home, '5000', '10000')
    state = approve_party(home, cook)
    first, _ = propose(cook, '1700', state['meal_id'])
    assert record(cook, first).status_code == 200
    second, _ = propose(cook, '200', state['meal_id'])
    assert any('Approved party amount' in reason for reason in second['blocking_reasons'])
    assert home.post(f'{base(home)}/purchases/{second["id"]}/approve', json={'version': second['version']}).status_code == 409
    assert record(cook, second).status_code == 409
    changed, _ = propose(cook, '1400', state['meal_id'])
    assert any('budget' in reason for reason in changed['blocking_reasons'])


def test_partial_receipt_cancel_retry_and_shared_calculation(demo):
    home, cook, _ = demo
    pantry(cook)
    incoming = order(cook)
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '250'
    response, payload = receipt(home, incoming['id'])
    assert response.status_code == 200, response.text
    assert response.json()['order']['outstanding_quantity'] == '100'
    assert response.json()['order']['received_quantity'] == '200'
    balance = next(row for row in home.get(base(home) + '/pantry').json() if row['ingredient_key'] == 'uncooked rice')
    assert balance['quantity'] == '700'
    assert item(groceries(home), 'uncooked rice')['remaining_to_buy'] == '250'
    retry = home.post(f'{base(home)}/orders/{incoming["id"]}/receipts', json=payload)
    assert retry.json()['receipt_id'] == response.json()['receipt_id']
    assert receipt(cook, incoming['id'], '101')[0].status_code == 422
    cancelled, _ = receipt(cook, incoming['id'], '0', remainder='cancelled')
    assert cancelled.status_code == 200
    assert cancelled.json()['order']['cancelled_quantity'] == '100'
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '350'
    assert groceries(cook) == groceries(home)


def test_two_equal_deliveries_different_action_ids(demo):
    home, cook, _ = demo
    pantry(cook)
    incoming = order(cook, order_data(outstanding_quantity='500'))
    for _ in range(2):
        assert receipt(home, incoming['id'])[0].status_code == 200
    assert home.get(base(home) + '/orders').json()[0]['received_quantity'] == '400'
    assert home.get(base(home) + '/pantry').json()[0]['quantity'] == '900'
    response, payload = receipt(home, incoming['id'], '0', remainder='delayed', expected_arrival=None)
    assert response.status_code == 200 and response.json()['order']['expected_arrival'] is None
    assert home.post(f'{base(home)}/orders/{incoming["id"]}/receipts', json={**payload, 'quantity': '1'}).status_code == 409


def test_new_purchase_enters_incoming_once_and_full_receipt(demo):
    home, cook, _ = demo
    limits(home)
    pantry(cook)
    proposal, _ = propose(cook)
    purchase = record(cook, proposal).json()
    assert len(purchase['lines']) == 1
    assert record(cook, proposal).json()['lines'] == purchase['lines']
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '250'
    response, _ = receipt(home, purchase['lines'][0]['id'], '300')
    assert response.status_code == 200 and response.json()['order']['outstanding_quantity'] == '0'
    assert home.get(base(home) + '/pantry').json()[0]['quantity'] == '800'
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '250'


def test_completion_atomic_failure_then_retry_and_removed_demand(demo):
    home, cook, _ = demo
    preview = cook.get(meal_path(cook) + '/completion').json()
    payload = {'client_key': str(uuid4()), **{key: preview[key] for key in ('version', 'usage')}}
    pantry(cook, quantity='1000')
    before = cook.get(base(cook) + '/pantry').json()
    response = cook.post(meal_path(cook) + '/complete', json=payload)
    assert response.status_code == 422 and 'dry dal' in response.json()['detail']
    assert cook.get(base(cook) + '/pantry').json() == before
    assert home.get(meal_path(home)).json()['completed_at'] is None
    for ingredient in preview['usage']:
        pantry(cook, ingredient['ingredient'], '10000', ingredient['unit'])
    response = cook.post(meal_path(cook) + '/complete', json=payload)
    assert response.status_code == 200, response.text
    after = cook.get(base(cook) + '/pantry').json()
    assert next(row for row in after if row['ingredient_key'] == 'uncooked rice')['quantity'] == '9100'
    assert cook.post(meal_path(cook) + '/complete', json=payload).status_code == 200
    assert cook.post(meal_path(cook) + '/complete', json={**payload, 'client_key': str(uuid4())}).status_code == 200
    assert cook.get(base(cook) + '/pantry').json() == after
    saved = home.get(meal_path(home)).json()
    assert saved['schedule_status'] == 'completed' and saved['cooking_tasks'] == []
    assert item(groceries(cook), 'uncooked rice')['total_needed'] == '150'
    assert home.get(meal_path(home)).json() == cook.get(meal_path(cook)).json()
    assert home.put(meal_path(home), json={'guest_count': 1}).status_code == 409
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': []}).status_code == 409


def test_completion_current_version_and_actual_usage_corrections(demo):
    home, cook, _ = demo
    preview = cook.get(meal_path(cook) + '/completion').json()
    assert home.put(meal_path(home), json={'guest_count': 6, 'is_party': True, 'serving_time': '19:00', 'dietary_rule': 'Vegetarian'}).status_code == 200
    payload = {'client_key': str(uuid4()), 'version': preview['version'], 'usage': preview['usage']}
    assert cook.post(meal_path(cook) + '/complete', json=payload).status_code == 409
    current = cook.get(meal_path(cook) + '/completion').json()
    payload['version'] = current['version']
    payload['usage'] = [{**line, 'quantity': '0'} for line in current['usage']]
    assert cook.post(meal_path(cook) + '/complete', json=payload).status_code == 200


@pytest.mark.parametrize('action', ['receipt', 'completion'])
def test_inventory_transaction_rollback_after_flushed_write(demo, monkeypatch, action):
    home, cook, _ = demo
    if action == 'receipt':
        pantry(cook)
        incoming = order(cook)
        path = f'{base(home)}/orders/{incoming["id"]}/receipts'
        payload = {'client_key': str(uuid4()), 'quantity': '200'}
    else:
        preview = cook.get(meal_path(cook) + '/completion').json()
        for ingredient in preview['usage']:
            pantry(cook, ingredient['ingredient'], '10000', ingredient['unit'])
        path = meal_path(cook) + '/complete'
        payload = {'client_key': str(uuid4()), 'version': preview['version'], 'usage': preview['usage']}
    before_stock = cook.get(base(cook) + '/pantry').json()
    before_orders = cook.get(base(cook) + '/orders').json()
    def fail(db):
        db.flush()
        raise SQLAlchemyError('Simulated storage failure after writing')
    with monkeypatch.context() as patch:
        patch.setattr(Session, 'commit', fail)
        response = cook.post(path, json=payload)
        assert response.status_code == 503
    assert cook.get(base(cook) + '/pantry').json() == before_stock
    assert cook.get(base(cook) + '/orders').json() == before_orders
    assert home.get(meal_path(home)).json()['completed_at'] is None


def test_permissions_all_actions(demo):
    home, cook, other = demo
    limits(home)
    proposal, payload = propose(cook)
    incoming = order(cook)
    for suffix in ('/purchases', '/spending', f'/meals/{SATURDAY}/dinner/party', f'/meals/{SATURDAY}/dinner/completion'):
        assert other.get(base(home) + suffix).status_code == 404
    for path, body in [(f'/orders/{incoming["id"]}/receipts', {'client_key': str(uuid4()), 'quantity': '0'}),
                       (f'/purchases/{proposal["id"]}/record', {}), (f'/purchases/{proposal["id"]}/approve', {'version': proposal['version']}),
                       ('/purchases', payload), (f'/meals/{SATURDAY}/dinner/complete', {'client_key': str(uuid4()), 'version': 'x', 'usage': []}),
                       (f'/meals/{SATURDAY}/dinner/party/submit', {}),
                       (f'/meals/{SATURDAY}/dinner/party/review', {'version': 'x'*64, 'decision': 'approved'})]:
        assert other.post(base(home) + path, json=body).status_code == 404
    assert home.post(base(home) + '/purchases', json=payload).status_code == 403
    assert home.post(f'{base(home)}/purchases/{proposal["id"]}/record', json={}).status_code == 403
    assert cook.post(f'{base(cook)}/purchases/{proposal["id"]}/approve', json={'version': proposal['version']}).status_code == 403
    assert cook.put(base(cook) + '/spending', json={'per_order_limit': '1', 'weekly_limit': '1'}).status_code == 403
    assert other.post(f'{base(other)}/orders/{incoming["id"]}/receipts', json={'client_key': str(uuid4()), 'quantity': '0'}).status_code == 404


def test_currency_rejects_fractional_paise_and_nonfinite(demo):
    home, cook, _ = demo
    for value in ['0.001', '-1', 'NaN', 'Infinity']:
        assert home.put(base(home) + '/spending', json={'per_order_limit': value, 'weekly_limit': '1000'}).status_code == 422


def test_legacy_endpoint_cannot_bypass_limits_and_purchase_eta_can_change(demo):
    home, cook, _ = demo
    assert cook.post(base(cook) + '/orders', json=order_data()).status_code == 409
    limits(home)
    proposal, _ = propose(cook)
    purchase = record(cook, proposal).json()
    line = purchase['lines'][0]
    correction = order_data(client_key=line['client_key'], expected_arrival='2026-12-05T18:45')
    response = cook.put(f'{base(cook)}/orders/{line["id"]}', json=correction)
    assert response.status_code == 200
    assert cook.put(f'{base(cook)}/orders/{line["id"]}', json={**correction, 'outstanding_quantity': '400'}).status_code == 409
    assert home.get(base(home) + '/purchases').json()[0]['actual_cost'] == '100.00'


def test_unknown_historical_cost_requires_owner_exception(demo):
    home, cook, _ = demo
    order(cook)
    limits(home)
    proposal, _ = propose(cook, '50')
    assert any('Unpriced legacy' in reason for reason in proposal['approval_required'])
    assert record(cook, proposal).status_code == 409
    assert home.get(base(home) + '/spending').json()['unpriced_legacy_lines'] == 1
    assert home.post(f'{base(home)}/purchases/{proposal["id"]}/approve', json={'version': proposal['version']}).status_code == 200
    assert record(cook, proposal).status_code == 200


@pytest.mark.parametrize('change', ['menu', 'budget', 'estimate', 'serving_time'])
def test_material_party_changes_require_new_review(demo, change):
    home, cook, _ = demo
    state = approve_party(home, cook)
    if change == 'menu':
        assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [state['snapshot']['menu'][1]['id']]}).status_code == 200
    elif change == 'serving_time':
        assert home.put(meal_path(home), json={'guest_count': 8, 'is_party': True, 'serving_time': '19:30', 'dietary_rule': 'Vegetarian'}).status_code == 200
    else:
        estimates = state['snapshot']['shopping_estimates']
        if change == 'estimate':
            estimates[0]['estimated_cost'] = '1.00'
        assert cook.put(meal_path(cook) + '/party', json={'budget': '3500' if change == 'budget' else '3000', 'estimates': estimates}).status_code == 200
    current = home.get(meal_path(home) + '/party').json()
    assert current['version'] != state['version'] and current['status'] == 'needs_review'


def test_local_week_boundary(demo):
    home, cook, _ = demo
    limits(home)
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 6, 18, 29, tzinfo=timezone.utc)  # Sunday 23:59 India
    purchase, _ = propose(cook, '100.01')
    assert record(cook, purchase).status_code == 200
    assert home.get(base(home) + '/spending').json()['committed_this_week'] == '100.01'
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 6, 18, 30, tzinfo=timezone.utc)  # Monday 00:00 India
    assert home.get(base(home) + '/spending').json()['committed_this_week'] == '0.00'


def test_simultaneous_purchases_cannot_both_spend_weekly_remainder(test_engine):
    # Separate connections and real commits (not the usual savepoint fixture).
    with Session(test_engine) as db:
        cook = db.scalar(select(User).where(User.email == 'cook@kitchen.demo'))
        cook_id = cook.id
        house = Household(name='Concurrent spending test', per_order_limit=1000, weekly_limit=1000)
        db.add(house); db.flush()
        house_id = house.id
        db.add(Membership(household_id=house_id, user_id=cook_id, role='cook'))
        ids = []
        for _ in range(2):
            payload = {'lines': [{'ingredient': 'rice', 'unit': 'g', 'quantity': '300', 'actual_cost': '600', 'expected_arrival': None}]}
            row = Purchase(household_id=house_id, client_key=str(uuid4()), payload=payload, amount=600, status='proposed', created_at=NOW)
            db.add(row); db.flush(); ids.append(row.id)
        db.commit()
    barrier = Barrier(2)
    def submit(purchase_id):
        with Session(test_engine) as db:
            user = db.get(User, cook_id)
            barrier.wait(timeout=10)
            try:
                record_purchase(house_id, purchase_id, now=NOW, user=user, db=db)
                return 200
            except HTTPException as error:
                return error.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, ids)) == [200, 409]
    with Session(test_engine) as db:
        assert len(db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.household_id == house_id)).all()) == 1


def test_simultaneous_duplicate_receipts_add_stock_once(test_engine):
    with Session(test_engine) as db:
        user = db.scalar(select(User).where(User.email == 'cook@kitchen.demo'))
        user_id = user.id
        house = Household(name='Concurrent receipt test'); db.add(house); db.flush()
        house_id = house.id
        db.add(Membership(household_id=house_id, user_id=user_id, role='cook'))
        db.add(PantryBalance(household_id=house_id, ingredient_key='uncooked rice', unit='g', state='confirmed', quantity=500))
        line = ExternalOrderLine(household_id=house_id, client_key=str(uuid4()), ingredient_key='uncooked rice', unit='g', ordered_quantity=300, outstanding_quantity=300, status='outstanding')
        db.add(line); db.flush(); line_id = line.id; db.commit()
    data = ReceiptInput(client_key=uuid4(), quantity=200)
    barrier = Barrier(2)
    def submit(_):
        with Session(test_engine) as db:
            user = db.get(User, user_id); barrier.wait(timeout=10)
            return receive(house_id, line_id, data, now=NOW, user=user, db=db)['receipt_id']
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(submit, range(2)))
    assert ids[0] == ids[1]
    with Session(test_engine) as db:
        assert db.scalar(select(PantryBalance.quantity).where(PantryBalance.household_id == house_id)) == Decimal(700)
