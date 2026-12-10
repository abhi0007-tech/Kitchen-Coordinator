"""Reviewer journey through real HTTP routes, LangGraph and isolated PostgreSQL.

DemoModel is an explicit deterministic model, not a live provider test.
"""
from datetime import datetime, timezone, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.main import app
from app.core.clock import current_time
from app.ai.dependencies import get_ai_model
from app.integrations.llm import ModelUnavailable
from app.features.households.models import Household
from app.demo.models import DemoSession

NOW = datetime(2030, 1, 3, 8, tzinfo=timezone.utc)  # Thursday, independent of wall clock.


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


@pytest.fixture
def kitchen(database):
    app.dependency_overrides[current_time] = lambda: NOW
    with TestClient(app) as client:
        user = ok(client.post('/api/demo/start', json={}))
        home = user['households'][0]
        client.home = home
        client.base = f'/api/households/{home["id"]}'
        client.friday, client.saturday = home['demo']['friday'], home['demo']['saturday']
        yield client


def role(client, value):
    return ok(client.post('/api/demo/role', json={'role': value}))


def meal(client, day=None):
    return f'{client.base}/meals/{day or client.saturday}/dinner'


def read(client, day=None):
    return ok(client.get(meal(client, day)))


def groceries(client):
    return ok(client.get(client.base + '/groceries', params={'start': client.friday, 'end': client.saturday}))


def rice(client):
    return next(i for i in groceries(client)['items'] if i['ingredient_key'] == 'uncooked rice')


def ask(client, message):
    return ok(client.post(client.base + '/assistant/drafts', json={'client_key': str(uuid4()), 'message': message,
        'context': {'surface': 'calendar', 'meal_date': client.saturday, 'slot': 'dinner'}}), 201)


def confirm(client, draft):
    return ok(client.post(f'{client.base}/assistant/drafts/{draft["id"]}/confirm', json={'version': draft['version']}))


def plan_party(client):
    draft = ask(client, 'Eight guests will join all four household members for a vegetarian Saturday dinner at 7 PM, budget ₹3,000.')
    assert draft['mode'] == 'demo' and draft['status'] == 'preview'
    change = draft['preview']['meals'][0]
    assert change['date'] == client.saturday
    assert change['before']['portions'] == 4 and change['after']['portions'] == 12
    assert read(client)['portions'] == 4  # Preview savepoint did not persist kitchen changes.
    assert confirm(client, draft)['status'] == 'confirmed'
    assert confirm(client, draft)['status'] == 'confirmed'
    role(client, 'cook')
    catalog = {r['slug']: r['id'] for r in ok(client.get(client.base + '/recipes'))}
    return ok(client.put(meal(client) + '/menu', json={'recipe_ids': [catalog['dal-tadka'], catalog['jeera-rice']]}))


def test_complete_reviewer_journey_and_refresh(kitchen):
    client = kitchen
    assert read(client, client.friday)['portions'] == 2
    dinner = plan_party(client)
    assert dinner['portions'] == 12
    assert [task['estimated_start'][11:16] for task in dinner['cooking_tasks']] == ['17:55', '18:35']
    ingredients = {i['name'].lower(): i['quantity'] for dish in dinner['menu'] for i in dish['ingredients']}
    assert ingredients['dry dal'] == '600' and ingredients['uncooked rice'] == '900'
    assert rice(client)['remaining_to_buy'] == '250'
    assert [(a['needed'], a['stock_covered'], a['orders_covered']) for a in rice(client)['allocations']] == [('150', '150', '0'), ('900', '350', '300')]
    saved = groceries(client)
    assert ok(client.get('/api/auth/me'))['households'][0]['role'] == 'cook'
    assert groceries(client) == saved
    role(client, 'household')
    assert read(client) == dinner and groceries(client) == saved
    assert ok(client.put(meal(client), json={'guest_count': 6, 'is_party': True,
        'serving_time': '19:00', 'dietary_rule': 'Vegetarian', 'dietary_tags': ['vegetarian']}))['portions'] == 10
    reduced = read(client)
    assert reduced['menu'][1]['ingredients'][0]['quantity'] == '750'
    assert rice(client)['remaining_to_buy'] == '100'
    role(client, 'cook')
    assert read(client) == reduced and rice(client)['remaining_to_buy'] == '100'
    # Resume does not reseed or undo the edit, including after a different wall date.
    app.dependency_overrides[current_time] = lambda: NOW + timedelta(days=2)
    resumed = ok(client.post('/api/demo/start', json={}))
    assert resumed['households'][0]['id'] == client.home['id']
    assert resumed['households'][0]['role'] == 'cook'
    assert read(client)['portions'] == 10 and rice(client)['remaining_to_buy'] == '100'


def test_independent_cookie_jars_cannot_read_or_write_each_other(kitchen):
    first = kitchen
    with TestClient(app) as second:
        other = ok(second.post('/api/demo/start', json={}))['households'][0]
        assert other['id'] != first.home['id']
        for path in [meal(first), first.base + '/pantry', first.base + '/orders', first.base + '/groceries', first.base + '/assistant/drafts']:
            assert second.get(path).status_code == 404
        assert second.put(meal(first), json={'guest_count': 99}).status_code == 404
        role(second, 'cook')
        assert second.put(first.base + '/pantry', json={'ingredient': 'rice', 'quantity': '9000', 'unit': 'g', 'state': 'confirmed'}).status_code == 404
        assert second.put(meal(first) + '/menu', json={'recipe_ids': []}).status_code == 404
        # Even a valid capability cannot be paired with an unrelated signed-in identity.
        second.cookies.set('kitchen_demo', first.cookies.get('kitchen_demo'))
        assert second.post('/api/demo/role', json={'role': 'household'}).status_code == 403
    assert read(first)['portions'] == 4


def test_role_switch_is_demo_only_and_has_no_identity_parameter(kitchen, database):
    with TestClient(app) as ordinary:
        assert ordinary.post('/api/demo/role', json={'role': 'cook'}).status_code == 401
        ok(ordinary.post('/api/auth/login', json={'email': 'household@kitchen.demo', 'password': 'KitchenDemo!2026'}))
        assert ordinary.post('/api/demo/role', json={'role': 'cook'}).status_code == 403
    assert kitchen.post('/api/demo/role', json={'role': 'cook', 'household_id': 1}).status_code == 422
    role(kitchen, 'cook')
    assert kitchen.put(meal(kitchen), json={'guest_count': 7}).status_code == 403
    role(kitchen, 'household')
    assert kitchen.put(kitchen.base + '/pantry', json={'ingredient': 'rice', 'quantity': '1', 'unit': 'g', 'state': 'confirmed'}).status_code == 403


def test_demo_clarification_and_discard_do_not_change_calendar(kitchen):
    client = kitchen
    draft = ask(client, 'Eight people for Saturday dinner.')
    assert draft['status'] == 'clarifying' and 'in addition' in draft['question'].lower()
    revised = ok(client.post(f'{client.base}/assistant/drafts/{draft["id"]}/reply', json={
        'version': draft['version'], 'client_key': str(uuid4()), 'message': 'eight total'}))
    assert revised['preview']['meals'][0]['after']['portions'] == 8
    assert read(client)['portions'] == 4
    discarded = ok(client.post(f'{client.base}/assistant/drafts/{draft["id"]}/discard', json={'version': revised['version']}))
    assert discarded['status'] == 'discarded'
    assert client.post(f'{client.base}/assistant/drafts/{draft["id"]}/confirm', json={'version': discarded['version']}).status_code == 409
    assert read(client)['portions'] == 4


def test_stale_demo_preview_requires_new_review(kitchen):
    client = kitchen
    draft = ask(client, 'Eight guests for Saturday dinner at 7 PM, vegetarian.')
    ok(client.put(meal(client), json={'guest_count': 2}))
    response = client.post(f'{client.base}/assistant/drafts/{draft["id"]}/confirm', json={'version': draft['version']})
    assert response.status_code == 409
    current = response.json()['detail']['current']
    assert current['version'] != draft['version']
    assert current['preview']['meals'][0]['before']['portions'] == 6
    assert read(client)['portions'] == 6
    confirm(client, current)
    assert read(client)['portions'] == 12


def test_failed_model_keeps_manual_forms_usable(kitchen):
    class Broken:
        mode = 'provider'
        def complete(self, *args):
            raise ModelUnavailable('Provider unavailable. Manual forms remain available.')
    app.dependency_overrides[get_ai_model] = lambda: Broken()
    before = read(kitchen)
    response = kitchen.post(kitchen.base + '/assistant/drafts', json={'client_key': str(uuid4()),
        'message': 'Eight guests Saturday.', 'context': {'surface': 'calendar'}})
    assert response.status_code == 503
    assert read(kitchen) == before
    assert ok(kitchen.put(meal(kitchen), json={'guest_count': 6}))['portions'] == 10


def test_party_review_receipt_retry_and_completion_are_not_double_counted(kitchen):
    client = kitchen
    plan_party(client)
    state = ok(client.put(meal(client) + '/party', json={'budget': '3000', 'estimates': []}))
    assert state['missing_prices']
    submitted = ok(client.post(meal(client) + '/party/submit', json={}))
    role(client, 'household')
    approved = ok(client.post(meal(client) + '/party/review', json={
        'version': submitted['version'], 'decision': 'approved', 'approved_amount': '3000'}))
    assert approved['status'] == 'approved'
    role(client, 'cook')
    order = ok(client.get(client.base + '/orders'))[0]
    payload = {'client_key': str(uuid4()), 'quantity': '200', 'remainder': 'expected'}
    receipt_url = f'{client.base}/orders/{order["id"]}/receipts'
    ok(client.post(receipt_url, json=payload))
    after = ok(client.get(client.base + '/pantry'))
    assert next(p for p in after if p['ingredient_key'] == 'uncooked rice')['quantity'] == '700'
    ok(client.post(receipt_url, json=payload))
    assert ok(client.get(client.base + '/pantry')) == after
    assert ok(client.get(client.base + '/orders'))[0]['outstanding_quantity'] == '100'
    # Complete Friday separately; its menu needs only the already measured stock.
    preview = ok(client.get(meal(client, client.friday) + '/completion'))
    complete = {'client_key': str(uuid4()), 'version': preview['version'], 'usage': preview['usage']}
    ok(client.post(meal(client, client.friday) + '/complete', json=complete))
    used = ok(client.get(client.base + '/pantry'))
    assert next(p for p in used if p['ingredient_key'] == 'uncooked rice')['quantity'] == '550'
    ok(client.post(meal(client, client.friday) + '/complete', json=complete))
    assert ok(client.get(client.base + '/pantry')) == used
    assert read(client, client.friday)['cooking_tasks'] == []


def test_demo_cookie_flags_disabled_and_no_repeat_seed(kitchen, database, monkeypatch):
    cookie = kitchen.cookies.get('kitchen_demo')
    with Session(database, join_transaction_mode='create_savepoint') as db:
        count = db.scalar(select(func.count()).select_from(Household))
        row = db.scalar(select(DemoSession).where(DemoSession.household_id == kitchen.home['id']))
        assert row.token_hash != cookie
    resumed = kitchen.post('/api/demo/start', json={})
    assert 'HttpOnly' in resumed.headers['set-cookie'] and 'SameSite=strict' in resumed.headers['set-cookie']
    with Session(database, join_transaction_mode='create_savepoint') as db:
        assert db.scalar(select(func.count()).select_from(Household)) == count
    monkeypatch.setenv('DEMO_ENABLED', 'false')
    assert kitchen.post('/api/demo/start', json={}).status_code == 404


def test_demo_dates_do_not_replace_real_schedule_clock(kitchen):
    app.dependency_overrides[current_time] = lambda: NOW + timedelta(days=2)
    normal = ok(kitchen.get(kitchen.base + '/schedule'))
    assert normal['today'] == kitchen.saturday and normal['is_preview'] is False
    preview = ok(kitchen.get(kitchen.base + '/schedule', params={'start_date': kitchen.friday}))
    assert preview['is_preview'] is True and preview['days'][0]['date'] == kitchen.friday


@pytest.mark.parametrize('offset', [0, 1], ids=['thursday', 'friday'])
def test_new_demo_today_has_real_menus_without_changing_friday_rice(database, offset):
    now = NOW + timedelta(days=offset)
    app.dependency_overrides[current_time] = lambda: now
    with TestClient(app) as client:
        home = ok(client.post('/api/demo/start', json={}))['households'][0]
        base = f'/api/households/{home["id"]}'
        schedule = ok(client.get(base + '/schedule'))
        meals = schedule['days'][0]['meals']
        assert [meal['slot'] for meal in meals] == ['breakfast', 'lunch', 'dinner']
        assert all(meal['menu'] and meal['serving_time'] for meal in meals)
        assert [meal['serving_time'] for meal in meals] == ['08:00:00', '13:00:00', '19:00:00']
        saved = ok(client.get(base + '/meals', params={'start': schedule['today'], 'end': schedule['today']}))
        role(client, 'cook')
        assert ok(client.get(base + '/meals', params={'start': schedule['today'], 'end': schedule['today']})) == saved
        plan = ok(client.get(base + '/groceries', params={'start': home['demo']['friday'], 'end': home['demo']['saturday']}))
        rice = next(item for item in plan['items'] if item['ingredient_key'] == 'uncooked rice')
        assert rice['total_needed'] == '150' and rice['pantry']['quantity'] == '500'
        assert len(rice['allocations']) == 1 and rice['allocations'][0]['meal_date'] == home['demo']['friday']
        ok(client.post('/api/demo/start', json={}))
        assert ok(client.get(base + '/meals', params={'start': schedule['today'], 'end': schedule['today']})) == saved
