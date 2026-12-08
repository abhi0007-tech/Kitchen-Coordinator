"""Conditional manual edits and purchase history on disposable PostgreSQL data."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, time
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.features.groceries.models import ExternalOrderLine
from app.features.households.models import Household, Membership, User
from app.features.meal_planning.service import calendar_view, write_meal
from app.features.meal_planning.models import MealEntry
from app.features.meal_planning.schemas import MealInput
from app.features.recipes.schemas import MenuInput
from app.features.recipes.service import write_menu
from test_calculations import rice_party
from test_groceries import base, demo, groceries, item, meal_path, order, order_data, pantry, SATURDAY
from test_purchasing import approve_party, limits, propose, record, receipt


def data(meal, **changes):
    return {key: meal[key] for key in ('absent_diner_ids', 'guest_count', 'skipped', 'is_party', 'serving_time', 'dietary_rule', 'dietary_tags')} | {
        'expected_version': meal['version'], **changes}


def test_meal_menu_stale_edits_and_duplicate_replacement(rice_party):
    home, cook, recipe_id = rice_party
    before = home.get(meal_path(home)).json()
    edit = data(before, guest_count=6)
    saved = home.put(meal_path(home), json=edit)
    assert saved.status_code == 200, saved.text
    assert saved.json()['portions'] == 10
    # A retry of the same replacement is a no-op, not 6 extra guests again.
    assert home.put(meal_path(home), json=edit).status_code == 200
    stale = home.put(meal_path(home), json=data(before, serving_time='19:30'))
    assert stale.status_code == 409 and stale.json()['detail']['current']['portions'] == 10
    chicken = next(row['id'] for row in cook.get(base(cook) + '/recipes').json() if row['slug'] == 'chicken-curry')
    stale = cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [chicken], 'expected_version': before['version']})
    assert stale.status_code == 409
    current = cook.get(meal_path(cook)).json()
    # A fresh conflicting menu is rejected too, without deleting saved dishes.
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [chicken], 'expected_version': current['version']}).status_code == 422
    assert cook.get(meal_path(cook)).json()['menu'][0]['id'] == recipe_id


def test_stale_pantry_check_cannot_erase_received_stock_and_eta_is_conditional(demo):
    home, cook, _ = demo
    balance = pantry(cook)
    incoming = order(cook)
    corrected = cook.put(f'{base(cook)}/orders/{incoming["id"]}', json=order_data(
        expected_version=incoming['version'], expected_arrival='2026-12-05T18:45'))
    assert corrected.status_code == 200
    stale = cook.put(f'{base(cook)}/orders/{incoming["id"]}', json=order_data(
        expected_version=incoming['version'], expected_arrival='2026-12-05T16:00'))
    assert stale.status_code == 409
    response, payload = receipt(home, incoming['id'], quantity='100')
    assert response.status_code == 200
    stale = cook.put(base(cook) + '/pantry', json={'ingredient': 'rice', 'unit': 'g', 'quantity': '500',
                                                 'state': 'confirmed', 'expected_version': balance['version']})
    assert stale.status_code == 409 and stale.json()['detail']['current']['quantity'] == '600'
    assert home.post(f'{base(home)}/orders/{incoming["id"]}/receipts', json=payload).status_code == 200
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] == '600'


def test_smaller_headcount_preserves_purchase_receipts_and_completion(rice_party):
    home, cook, _ = rice_party
    limits(home)
    proposal, _ = propose(cook)
    placed = record(cook, proposal)
    assert placed.status_code == 200, placed.text
    assert record(cook, proposal).status_code == 200
    purchase_before = home.get(base(home) + '/purchases').json()[0]
    assert item(groceries(cook), 'uncooked rice')['remaining_to_buy'] == '50'
    meal = home.get(meal_path(home)).json()
    assert home.put(meal_path(home), json=data(meal, guest_count=6)).status_code == 200
    rice = item(groceries(cook), 'uncooked rice')
    assert (rice['total_needed'], rice['orders_covered'], rice['remaining_to_buy']) == ('500', '250', '0')
    incoming = cook.get(base(cook) + '/orders').json()[0]
    assert incoming['ordered_quantity'] == incoming['outstanding_quantity'] == '300'
    response, payload = receipt(home, incoming['id'], quantity='300')
    assert response.status_code == 200
    assert home.post(f'{base(home)}/orders/{incoming["id"]}/receipts', json=payload).status_code == 200
    preview = cook.get(meal_path(cook) + '/completion').json()
    action = {'client_key': str(uuid4()), 'version': preview['version'], 'usage': preview['usage']}
    assert cook.post(meal_path(cook) + '/complete', json=action).status_code == 200
    assert cook.post(meal_path(cook) + '/complete', json=action).status_code == 200
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] == '50'
    assert groceries(cook)['items'] == []
    after = home.get(base(home) + '/purchases').json()[0]
    for key in ('id', 'payload', 'amount', 'actual_cost', 'committed_at'):
        assert after[key] == purchase_before[key]
    assert after['lines'][0]['ordered_quantity'] == after['lines'][0]['received_quantity'] == '300'


def test_database_rejects_inconsistent_order_history(database, clients):
    with Session(database, join_transaction_mode='create_savepoint') as db:
        for values in ({'ordered_quantity': 300, 'outstanding_quantity': 200},
                       {'ordered_quantity': 300, 'outstanding_quantity': 300, 'status': 'cancelled'}):
            with pytest.raises(IntegrityError), db.begin_nested():
                db.add(ExternalOrderLine(household_id=clients['cook'].household_id, client_key=str(uuid4()),
                                          ingredient_key='uncooked rice', unit='g', **({'status': 'outstanding'} | values)))
                db.flush()


def test_party_plan_conditional_write_and_server_history_total(demo):
    home, cook, _ = demo
    approved = approve_party(home, cook)
    current = home.get(meal_path(home) + '/party').json()
    assert current['history'][0]['estimated_cost'] == current['estimated_cost'] == '1800.00'
    assert current['history'][0]['missing_prices'] == []
    meal = home.get(meal_path(home)).json()
    assert home.put(meal_path(home), json=data(meal, guest_count=6)).status_code == 200
    stale = cook.put(meal_path(cook) + '/party', json={'budget': '2500',
        'estimates': approved['snapshot']['shopping_estimates'], 'expected_version': current['version']})
    assert stale.status_code == 409
    after = home.get(meal_path(home) + '/party').json()
    assert after['snapshot']['budget'] == '3000.00' and after['status'] == 'needs_review'
    assert after['history'][0]['estimated_cost'] == '1800.00'


def test_concurrent_household_and_cook_edits_require_refresh(test_engine):
    day = date(2026, 12, 5)
    with Session(test_engine) as db:
        owner = db.scalar(select(User).where(User.email == 'household@kitchen.demo'))
        cook = db.scalar(select(User).where(User.email == 'cook@kitchen.demo'))
        owner_id, cook_id = owner.id, cook.id
        house = Household(name='Concurrent menu and attendance'); db.add(house); db.flush()
        house_id = house.id
        db.add_all([Membership(household_id=house_id, user_id=owner_id, role='household'),
                    Membership(household_id=house_id, user_id=cook_id, role='cook')])
        write_meal(db, house_id, day, 'dinner', MealInput(guest_count=8, serving_time=time(19)), owner)
        db.flush()
        before = next(m for m in calendar_view(db, house_id, day, day) if m['slot'] == 'dinner')
        db.commit()
    from app.features.recipes.models import Recipe
    with Session(test_engine) as db:
        recipe_id = db.scalar(select(Recipe.id).where(Recipe.slug == 'jeera-rice'))
    barrier = Barrier(2)
    def submit(role):
        with Session(test_engine) as db:
            user = db.get(User, owner_id if role == 'household' else cook_id)
            # Keep an old ORM object alive: permission/row locks alone do not
            # automatically refresh SQLAlchemy's identity map after waiting.
            cached_entry = db.get(MealEntry, before['id'])
            assert cached_entry.guest_count == 8
            barrier.wait(timeout=10)
            try:
                if role == 'household':
                    write_meal(db, house_id, day, 'dinner', MealInput(guest_count=6, serving_time=time(19), expected_version=before['version']), user)
                else:
                    write_menu(db, house_id, day, 'dinner', MenuInput(recipe_ids=[recipe_id], expected_version=before['version']), user)
                db.commit()
                return 200
            except HTTPException as error:
                db.rollback()
                return error.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, ('household', 'cook'))) == [200, 409]
    # The loser can reload and reapply without losing the winner's change.
    with Session(test_engine) as db:
        meal = next(m for m in calendar_view(db, house_id, day, day) if m['slot'] == 'dinner')
        if meal['guest_count'] == 6:
            write_menu(db, house_id, day, 'dinner', MenuInput(recipe_ids=[recipe_id], expected_version=meal['version']), db.get(User, cook_id))
        else:
            write_meal(db, house_id, day, 'dinner', MealInput(guest_count=6, serving_time=time(19), expected_version=meal['version']), db.get(User, owner_id))
        db.commit()
        final = next(m for m in calendar_view(db, house_id, day, day) if m['slot'] == 'dinner')
        assert final['guest_count'] == 6 and final['menu'][0]['id'] == recipe_id


def test_grocery_snapshot_holds_shared_household_lock(test_engine):
    from app.features.groceries.service import grocery_plan
    with Session(test_engine) as reader:
        house_id = reader.scalar(select(Membership.household_id).join(User).where(
            User.email == 'household@kitchen.demo', Membership.role == 'household').order_by(Membership.household_id))
        grocery_plan(reader, house_id, date(2026, 12, 4), date(2026, 12, 5))
        with Session(test_engine) as writer:
            writer.execute(text("SET LOCAL lock_timeout = '200ms'"))
            with pytest.raises(OperationalError):
                writer.scalar(select(Household).where(Household.id == house_id).with_for_update())
        reader.rollback()
    with Session(test_engine) as writer:
        writer.execute(text("SET LOCAL lock_timeout = '200ms'"))
        assert writer.scalar(select(Household).where(Household.id == house_id).with_for_update()) is not None
