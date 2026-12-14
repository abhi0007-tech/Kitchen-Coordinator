"""Real PostgreSQL authorization with two households and overlapping cook assignments."""
from copy import deepcopy
from datetime import datetime, timezone
import re
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.ai.dependencies import get_ai_model
from app.ai.models import AssistantDraft
from app.ai.routes import message as create_draft
from app.ai.schemas import MessageInput
from app.core.auth import require_household
from app.core.clock import current_time
from app.core.permissions import can_perform
from app.features.groceries.models import ExternalOrderLine, Purchase
from app.features.households.models import Diner, Household, Membership, User
from app.features.pantry.models import PantryBalance
from app.main import app
from app.seed import DEMO_PASSWORD

DAY = '2026-12-05'
NOW = datetime(2026, 12, 3, 8, tzinfo=timezone.utc)


class RecordingModel:
    mode = 'stub'

    def __init__(self):
        self.calls, self.responses = [], []
        self.on_call = None

    def complete(self, schema, instructions, payload):
        self.calls.append(deepcopy(payload))
        if self.on_call:
            callback, self.on_call = self.on_call, None
            callback()
        return schema.model_validate(self.responses.pop(0) if self.responses else {'question': 'Which meal should I use?'})


def base(household):
    return f'/api/households/{household}'


def meal(household):
    return base(household) + f'/meals/{DAY}/dinner'


def purchase_payload(**changes):
    return {'client_key': str(uuid4()), 'lines': [
        {'ingredient': 'rice', 'quantity': '10', 'unit': 'g', 'actual_cost': '1'},
    ], **changes}


def ask(k, household):
    response = k.cook.post(base(household) + '/assistant/drafts', json={
        'client_key': str(uuid4()), 'message': 'Please check this meal.',
        'context': {'surface': 'meal', 'meal_date': DAY, 'slot': 'dinner'},
    })
    return response


@pytest.fixture
def kitchens(clients, database):
    owner, cook, other_owner = clients['household'], clients['cook'], clients['other']
    a, b = owner.household_id, other_owner.household_id
    model = RecordingModel()
    app.dependency_overrides[get_ai_model] = lambda: model
    app.dependency_overrides[current_time] = lambda: NOW
    with Session(database, join_transaction_mode='create_savepoint') as db:
        original_cook = db.scalar(select(User).where(User.email == 'cook@kitchen.demo'))
        cook_id = original_cook.id
        # Earlier concurrency tests commit private extra households in this test
        # schema. Keep this scenario at exactly two assignments; the outer test
        # transaction restores those unrelated rows when this fixture finishes.
        db.execute(delete(Membership).where(Membership.user_id == cook_id, Membership.household_id.not_in([a, b])))
        one = User(name='One-household cook', email='one-cook@kitchen.test', password_hash=original_cook.password_hash)
        db.add(one); db.flush()
        db.add_all([Membership(household_id=b, user_id=cook_id, role='cook'),
                    Membership(household_id=a, user_id=one.id, role='cook')])
        orders = []
        for household, quantity in [(a, 111), (b, 222)]:
            db.add(PantryBalance(household_id=household, ingredient_key='uncooked rice', unit='g', state='confirmed', quantity=quantity))
            order = ExternalOrderLine(household_id=household, client_key=str(uuid4()), ingredient_key='uncooked rice',
                                      unit='g', ordered_quantity=10, outstanding_quantity=10, status='outstanding')
            db.add(order); db.flush(); orders.append(order.id)
        db.commit()
    response = other_owner.put(meal(b), json={'is_party': True, 'serving_time': '19:00'})
    assert response.status_code == 200
    meal_b = response.json()['id']
    response = other_owner.post(base(b) + '/rules', json={'description': 'B vegetarian rule', 'category': 'dietary', 'strictness': 'required', 'required_tags': ['vegetarian']})
    assert response.status_code == 201
    rule_b = response.json()
    response = cook.post(base(b) + '/purchases', json=purchase_payload())
    assert response.status_code == 201
    purchase_b = response.json()
    with TestClient(app) as one_cook:
        assert one_cook.post('/api/auth/login', json={'email': 'one-cook@kitchen.test', 'password': DEMO_PASSWORD}).status_code == 200
        yield SimpleNamespace(a=a, b=b, owner=owner, other_owner=other_owner, cook=cook, one=one_cook,
                              cook_id=cook_id, db=database, model=model, order_a=orders[0], order_b=orders[1],
                              meal_b=meal_b, rule_b=rule_b, purchase_b=purchase_b)


def all_household_requests():
    """Valid bodies reach each handler, rather than passing on a validation error."""
    rule = {'description': 'Vegetarian', 'category': 'dietary', 'strictness': 'required'}
    order = {'ingredient': 'rice', 'unit': 'g', 'outstanding_quantity': '10'}
    message = {'client_key': str(uuid4()), 'message': 'Plan dinner', 'context': {'surface': 'calendar'}}
    confirmation = {'version': 'x'}
    return [
        ('GET', '/settings', None),
        ('PUT', '/settings', {'expected_version': 'a' * 64, 'meal_times': {'breakfast': '08:00', 'lunch': '13:00', 'dinner': '19:00'}, 'grocery_purchaser': 'cook'}),
        ('POST', f'/meals/{DAY}/dinner/ideas', {}),
        ('POST', f'/meals/{DAY}/dinner/start', {'expected_version': 'a' * 64}),
        ('POST', f'/meals/{DAY}/dinner/ingredient-check', {'ingredient': 'rice', 'unit': 'g', 'state': 'available', 'expected_version': 'a' * 64, 'pantry_version': 'b' * 64}),
        ('GET', '/rules', None), ('POST', '/rules', rule), ('PUT', '/rules/1', rule), ('DELETE', '/rules/1', None),
        ('GET', f'/meals?start={DAY}&end={DAY}', None), ('GET', f'/meals/{DAY}/dinner', None),
        ('PUT', f'/meals/{DAY}/dinner', {}), ('GET', '/schedule', None), ('GET', '/recipes', None),
        ('PUT', f'/meals/{DAY}/dinner/menu', {'recipe_ids': []}),
        ('POST', f'/meals/{DAY}/dinner/selection', {'recipe_ids': [1], 'expected_version': 'a' * 64}),
        ('POST', f'/meals/{DAY}/dinner/prepared', {'client_key': str(uuid4()), 'expected_version': 'a' * 64}),
        ('PUT', f'/meals/{DAY}/dinner/dish-request', {'recipe_ids': [], 'expected_version': 'a' * 64}),
        ('GET', '/dish-requests', None),
        ('POST', f'/meals/{DAY}/dinner/dish-request/seen', {'expected_revision': 1}),
        ('GET', '/pantry', None), ('PUT', '/pantry', {'ingredient': 'rice', 'unit': 'g', 'state': 'confirmed', 'quantity': '500'}),
        ('GET', '/orders', None), ('POST', '/orders', order), ('PUT', '/orders/1', order),
        ('GET', '/groceries', None), ('GET', f'/meals/{DAY}/dinner/ingredients', None),
        ('GET', f'/meals/{DAY}/dinner/party', None), ('PUT', f'/meals/{DAY}/dinner/party', {'budget': '3000', 'estimates': []}),
        ('POST', f'/meals/{DAY}/dinner/party/submit', {}),
        ('POST', f'/meals/{DAY}/dinner/party/review', {'version': 'x' * 64, 'decision': 'approved'}),
        ('GET', '/spending', None), ('PUT', '/spending', {'per_order_limit': '100', 'weekly_limit': '1000'}),
        ('GET', '/purchases', None), ('POST', '/purchases', purchase_payload()),
        ('POST', '/purchases/1/approve', confirmation), ('POST', '/purchases/1/record', {}),
        ('POST', '/orders/1/receipts', {'client_key': str(uuid4()), 'quantity': '0'}),
        ('GET', f'/meals/{DAY}/dinner/completion', None),
        ('POST', f'/meals/{DAY}/dinner/complete', {'client_key': str(uuid4()), 'version': 'x', 'usage': []}),
        ('GET', '/weekly-plan', None),
        ('POST', '/weekly-plan/drafts', {'client_key': str(uuid4()), 'start': DAY}),
        ('PATCH', '/weekly-plan/drafts/not-owned', {'version': 'x' * 64, 'menus': []}),
        ('POST', '/weekly-plan/drafts/not-owned/confirm', confirmation),
        ('POST', '/weekly-plan/drafts/not-owned/discard', confirmation),
        ('GET', '/assistant/config', None), ('GET', '/assistant/drafts', None), ('GET', '/assistant/drafts/not-owned', None),
        ('POST', '/assistant/drafts', message),
        ('POST', '/assistant/drafts/not-owned/reply', {'client_key': str(uuid4()), 'message': 'Dinner', 'version': 'x'}),
        ('PATCH', '/assistant/drafts/not-owned', {'version': 'x', 'intent': {}}),
        ('POST', '/assistant/drafts/not-owned/discard', confirmation), ('POST', '/assistant/drafts/not-owned/confirm', confirmation),
    ]


def assert_denied_everywhere(client, household):
    # Current FastAPI can keep included routers behind lazy wrapper objects.
    # Use the public API contract so the coverage set cannot be vacuously empty.
    methods = {'get', 'post', 'put', 'patch', 'delete'}
    routes = [(method.upper(), path) for path, operations in app.openapi()['paths'].items()
              if path.startswith('/api/households/') for method in operations if method in methods]
    assert routes
    covered = set()
    for method, suffix, body in all_household_requests():
        url = base(household) + suffix
        response = client.request(method, url, **({'json': body} if body is not None else {}))
        assert response.status_code == 404, (method, suffix, response.text)
        assert response.headers.get('X-Household-Access') == 'unavailable', (method, suffix)
        for route_method, path in routes:
            pattern = re.sub(r'\\\{[^}]+\\\}', '[^/]+', re.escape(path))
            if method == route_method and re.fullmatch(pattern, url.split('?')[0]):
                covered.add((method, path))
    expected = set(routes)
    assert covered == expected, f'Untested household routes: {expected - covered}'


def test_cook_assignments_are_independent_per_household(kitchens):
    k = kitchens
    assert {h['id'] for h in k.cook.get('/api/auth/me').json()['households']} == {k.a, k.b}
    assert {h['id'] for h in k.one.get('/api/auth/me').json()['households']} == {k.a}
    recipe = k.cook.get(base(k.a) + '/recipes').json()[0]['id']
    for household in (k.a, k.b):
        assert k.cook.get(meal(household)).status_code == 200
        assert k.cook.put(meal(household) + '/menu', json={'recipe_ids': [recipe]}).status_code == 200
    assert k.one.put(meal(k.a) + '/menu', json={'recipe_ids': []}).status_code == 200
    assert k.one.put(meal(k.b) + '/menu', json={'recipe_ids': []}).status_code == 404
    assert k.owner.put(meal(k.a) + '/menu', json={'recipe_ids': []}).status_code == 403
    assert k.cook.put(meal(k.a), json={'guest_count': 2}).status_code == 403


def test_every_household_route_checks_assignment_before_data_or_model(kitchens):
    assert_denied_everywhere(kitchens.one, kitchens.b)
    assert kitchens.model.calls == []


def test_foreign_nested_ids_are_hidden_even_for_a_cook_assigned_to_both(kitchens):
    k = kitchens
    original = k.other_owner.get(meal(k.b)).json()
    foreign_id = original['usual_diners'][0]['id']
    assert k.owner.put(meal(k.a), json={'absent_diner_ids': [foreign_id]}).status_code == 422
    rule = {key: value for key, value in k.rule_b.items() if key not in {'id', 'household_id'}}
    assert k.owner.put(base(k.a) + f'/rules/{k.rule_b["id"]}', json=rule).status_code == 404
    assert k.owner.delete(base(k.a) + f'/rules/{k.rule_b["id"]}').status_code == 404
    assert k.cook.post(base(k.a) + '/purchases', json=purchase_payload(meal_id=k.meal_b)).status_code == 404
    assert k.cook.post(base(k.a) + f'/purchases/{k.purchase_b["id"]}/record', json={}).status_code == 404
    assert k.owner.post(base(k.a) + f'/purchases/{k.purchase_b["id"]}/approve', json={'version': k.purchase_b['version']}).status_code == 404
    assert k.cook.put(base(k.a) + f'/orders/{k.order_b}', json={'ingredient': 'rice', 'unit': 'g', 'outstanding_quantity': '3'}).status_code == 404
    assert k.cook.post(base(k.a) + f'/orders/{k.order_b}/receipts', json={'client_key': str(uuid4()), 'quantity': '1'}).status_code == 404
    assert k.other_owner.get(meal(k.b)).json() == original
    assert k.cook.get(base(k.b) + '/orders').json()[0]['outstanding_quantity'] == '10'
    assert k.cook.get(base(k.a) + '/purchases').json() == []


def test_drafts_are_private_to_both_household_and_user(kitchens):
    k = kitchens
    draft = ask(k, k.b).json()
    path = base(k.a) + '/assistant/drafts/' + draft['id']
    assert k.cook.get(path).status_code == 404
    assert k.cook.patch(path, json={'version': draft['version'], 'intent': {}}).status_code == 404
    for action in ('confirm', 'discard'):
        assert k.cook.post(path + '/' + action, json={'version': draft['version']}).status_code == 404
    own_draft = ask(k, k.a).json()
    assert k.one.get(base(k.a) + '/assistant/drafts/' + own_draft['id']).status_code == 404


def test_langgraph_only_receives_the_selected_household_data(kitchens):
    k = kitchens
    for household, stock, order in [(k.a, '111', k.order_a), (k.b, '222', k.order_b)]:
        response = ask(k, household)
        assert response.status_code == 201
        context = k.model.calls[-1]['context']
        assert context['selected_meal']['meal_date'] == DAY
        assert 'household_id' not in context['selected_meal']
        assert not {'pantry', 'orders', 'recipes'} & context.keys()
        # Cook extraction does not need any household's individual diners.
        assert 'diners' not in context and 'signed_in_name' not in context


def test_revoked_cook_loses_all_old_page_actions_but_keeps_other_assignment(kitchens):
    k = kitchens
    draft = ask(k, k.a).json()
    with Session(k.db, join_transaction_mode='create_savepoint') as db:
        db.execute(delete(Membership).where(Membership.household_id == k.a, Membership.user_id == k.cook_id))
        db.commit()
    assert_denied_everywhere(k.cook, k.a)
    assert k.cook.post(base(k.a) + f'/assistant/drafts/{draft["id"]}/confirm', json={'version': draft['version']}).status_code == 404
    assert len(k.model.calls) == 1
    assert {h['id'] for h in k.cook.get('/api/auth/me').json()['households']} == {k.b}
    assert k.cook.get(meal(k.b)).status_code == 200
    assert k.one.get(meal(k.a)).status_code == 200


@pytest.mark.parametrize('result', [
    {'question': 'Which meal?'},
    {'menu_requests': [{'date_text': DAY, 'slot': 'dinner'}]},
])
def test_revocation_during_model_call_stops_draft_and_followup_steps(test_engine, result):
    # Use separate committed transactions: rolling back the failed AI request
    # must not accidentally undo the assignment administrator's revocation.
    with Session(test_engine) as db:
        user_id = db.scalar(select(User.id).where(User.email == 'cook@kitchen.demo'))
        household = Household(name='In-flight revocation test')
        db.add(household); db.flush(); household_id = household.id
        db.add(Membership(household_id=household_id, user_id=user_id, role='cook'))
        db.add(PantryBalance(household_id=household_id, ingredient_key='uncooked rice', unit='g', state='confirmed', quantity=111))
        db.commit()
    model = RecordingModel()
    model.responses.append(result)
    def revoke():
        with Session(test_engine) as db:
            db.execute(delete(Membership).where(Membership.household_id == household_id, Membership.user_id == user_id))
            db.commit()
    model.on_call = revoke
    with Session(test_engine) as db:
        with pytest.raises(HTTPException) as error:
            create_draft(household_id, MessageInput(client_key=uuid4(), message='Please plan dinner.',
                         context={'surface': 'meal', 'meal_date': DAY, 'slot': 'dinner'}),
                         now=NOW, user=db.get(User, user_id), db=db, model=model)
        assert error.value.status_code == 404
        db.rollback()
    assert len(model.calls) == 1
    with Session(test_engine) as db:
        assert db.get(Membership, (household_id, user_id)) is None
        assert db.scalar(select(func.count()).select_from(AssistantDraft).where(AssistantDraft.household_id == household_id)) == 0
        assert db.scalar(select(PantryBalance.quantity).where(PantryBalance.household_id == household_id)) == 111


def test_permission_check_refreshes_a_cached_membership(kitchens):
    k = kitchens
    with Session(k.db, join_transaction_mode='create_savepoint') as db:
        user = db.get(User, k.cook_id)
        cached = require_household(k.b, user, db)
        assert cached.role == 'cook'
        k.db.execute(update(Membership).where(Membership.household_id == k.b, Membership.user_id == k.cook_id).values(role='household'))
        with pytest.raises(HTTPException) as error:
            require_household(k.b, user, db, action='menus.write')
        assert error.value.status_code == 403
        assert require_household(k.b, user, db, action='meals.write').role == 'household'


def test_existing_manual_delivery_permissions_are_preserved(kitchens):
    k = kitchens
    for client in (k.owner, k.cook):
        response = client.post(base(k.a) + f'/orders/{k.order_a}/receipts', json={'client_key': str(uuid4()), 'quantity': '0'})
        assert response.status_code == 200
    assert k.owner.put(base(k.a) + '/pantry', json={'ingredient': 'rice', 'unit': 'g', 'quantity': '1', 'state': 'confirmed'}).status_code == 403
    assert k.cook.put(base(k.a) + '/spending', json={'per_order_limit': '1', 'weekly_limit': '1'}).status_code == 403


def test_undefined_assignment_management_and_unknown_actions_fail_closed(kitchens):
    k = kitchens
    with Session(k.db, join_transaction_mode='create_savepoint') as db:
        for user in db.scalars(select(User).join(Membership).where(Membership.household_id == k.a)):
            for action in ('assignments.manage', 'unknown.action'):
                with pytest.raises(HTTPException) as error:
                    require_household(k.a, user, db, action=action)
                assert error.value.status_code == 403
    assert not can_perform('administrator', 'read')
