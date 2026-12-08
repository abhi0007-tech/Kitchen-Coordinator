"""Risk boundaries across planning, AI, inventory and concurrent purchases."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.groceries.models import ExternalOrderLine, Purchase
from app.features.groceries.purchasing_routes import propose_purchase, record_purchase
from app.features.groceries.purchasing_schemas import PurchaseInput
from app.features.households.models import Household, Membership, User
from app.features.pantry.models import PantryBalance
from test_assistant import ask, confirm, model
from test_calculations import rice_party
from test_groceries import base, groceries, item, meal_path, pantry, FRIDAY, SATURDAY
from test_purchasing import limits, propose, receipt, record, NOW
from test_suggestions import suggest


def test_offline_guard_stops_real_transport_but_allows_fake_provider():
    with httpx.Client(trust_env=False) as client, pytest.raises(AssertionError, match='External HTTP'):
        client.get('https://must-not-resolve.invalid/v1')
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200))) as client:
        assert client.get('https://fake-provider.invalid/v1').status_code == 200


def test_away_day_updates_all_slots_only_after_one_confirmation(clients, model):
    home, cook = clients['household'], clients['cook']
    # There is no separate away-day record: all three meal absences are saved
    # together by the existing multi-meal draft transaction.
    intent = {'meals': [{'date_text': FRIDAY, 'slot': slot, 'absent_names': ['Rahul', 'Rahul']}
                        for slot in ['breakfast', 'lunch', 'dinner']]}
    draft, _ = ask(home, model, intent, 'Rahul is away all Friday, for breakfast, lunch and dinner.', day=FRIDAY)
    assert draft['status'] == 'preview' and len(draft['preview']['meals']) == 3
    for slot in ['breakfast', 'lunch', 'dinner']:
        assert home.get(meal_path(home, FRIDAY, slot)).json()['portions'] == 4
    assert confirm(home, draft).status_code == confirm(home, draft).status_code == 200
    for client in [home, cook]:
        for slot in ['breakfast', 'lunch', 'dinner']:
            meal = client.get(meal_path(client, FRIDAY, slot)).json()
            assert meal['portions'] == 3 and len(meal['absent_diner_ids']) == 1
            assert client.get(meal_path(client, SATURDAY, slot)).json()['portions'] == 4


def test_weekly_target_and_quality_preference_remain_advisory(rice_party):
    home, cook, recipe_id = rice_party
    for rule in [dict(description='Aim for two non-vegetarian dinners', category='weekly_target',
                      strictness='target', weekly_count=2, meal_slots=['dinner']),
                 dict(description='Prefer organic rice', category='grocery', strictness='preferred')]:
        assert home.post(base(home) + '/rules', json=rule).status_code == 201
    response = cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipe_id]})
    assert response.status_code == 200 and not response.json()['needs_review']
    assert any(r['category'] == 'weekly_target' for r in response.json()['applicable_rules'])
    rice = item(groceries(cook), 'uncooked rice')
    assert rice['remaining_to_buy'] == '350'
    assert any(r['description'] == 'Prefer organic rice' for r in rice['grocery_choices'])


def test_incompatible_purchased_units_never_cover_or_inflate_weight_stock(rice_party):
    home, cook, _ = rice_party
    limits(home)
    purchase, _ = propose(cook, quantity='2.5', unit='cups')
    assert record(cook, purchase).status_code == 200
    rice = item(groceries(cook), 'uncooked rice')
    assert rice['unit_review'] and rice['orders_covered'] == '0' and rice['remaining_to_buy'] == '350'
    assert groceries(cook)['orders'][0]['timing_status'] == 'unit_review'
    incoming = cook.get(base(cook) + '/orders').json()[0]
    pantry(cook, quantity='0', unit='cups')
    result, payload = receipt(cook, incoming['id'], quantity='2.5')
    assert result.status_code == 200
    assert cook.post(f"{base(cook)}/orders/{incoming['id']}/receipts", json=payload).status_code == 200
    stocks = {(r['ingredient_key'], r['unit']): r['quantity'] for r in cook.get(base(cook) + '/pantry').json()}
    assert stocks['uncooked rice', 'g'] == '250'
    assert stocks['uncooked rice', 'cups'] == '2.5'
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '350'


def test_invalid_suggestion_preserves_every_saved_input_and_manual_menu(rice_party, model):
    _, cook, recipe_id = rice_party
    paths = [meal_path(cook), base(cook) + '/pantry', base(cook) + '/orders', base(cook) + '/purchases']
    before = [cook.get(path).json() for path in paths]
    response = suggest(cook, model, [999999999])
    assert response.status_code == 422 and 'recipe ID' in response.json()['detail']
    assert [cook.get(path).json() for path in paths] == before
    assert cook.get(base(cook) + '/assistant/drafts').json() == []
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipe_id]}).status_code == 200
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '350'


def test_concurrent_duplicate_proposal_and_record_create_one_supply(test_engine):
    # Independent connections and real commits exercise PostgreSQL locks and
    # uniqueness; savepoints/SQLite cannot prove this behavior.
    with Session(test_engine) as db:
        user_id = db.scalar(select(User.id).where(User.email == 'cook@kitchen.demo'))
        house = Household(name='Duplicate purchase race', per_order_limit=1000, weekly_limit=1000)
        db.add(house); db.flush(); household_id = house.id
        db.add(Membership(household_id=household_id, user_id=user_id, role='cook'))
        db.commit()
    data = PurchaseInput(client_key=uuid4(), lines=[dict(ingredient='rice', quantity='300', unit='g', actual_cost='100')])
    barrier = Barrier(2)

    def propose_once(_):
        with Session(test_engine) as db:
            user = db.get(User, user_id)
            barrier.wait(timeout=15)
            return propose_purchase(household_id, data, now=NOW, user=user, db=db)['id']

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(propose_once, range(2)))
    assert ids[0] == ids[1]
    barrier = Barrier(2)

    def record_once(_):
        with Session(test_engine) as db:
            user = db.get(User, user_id)
            barrier.wait(timeout=15)
            return record_purchase(household_id, ids[0], now=NOW, user=user, db=db)['id']

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(record_once, range(2))) == ids
    with Session(test_engine) as db:
        assert db.scalar(select(func.count()).select_from(Purchase).where(Purchase.household_id == household_id)) == 1
        lines = db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.household_id == household_id)).all()
        assert len(lines) == 1 and lines[0].ordered_quantity == lines[0].outstanding_quantity == 300
        assert db.scalar(select(func.count()).select_from(PantryBalance).where(PantryBalance.household_id == household_id)) == 0
