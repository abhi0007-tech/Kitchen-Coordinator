"""Shared calculations exercised through PostgreSQL, HTTP and stubbed AI."""

from decimal import Decimal, localcontext

import pytest
from sqlalchemy.orm import Session

from app.features.pantry.coverage import requirements
from app.features.recipes.ingredients import dish_requirements, meal_requirements
from app.features.recipes.models import Recipe, RecipeIngredient
from test_assistant import ask, confirm, model
from test_groceries import base, demo, groceries, item, meal_path, pantry, SATURDAY, FRIDAY


@pytest.fixture
def rice_party(clients):
    home, cook = clients['household'], clients['cook']
    # A separate recipe, not a modification of the 300 g jeera-rice demo seed.
    with Session(cook.test_connection, join_transaction_mode='create_savepoint') as db:
        recipe = Recipe(slug='acceptance-rice', name='Acceptance rice', dietary_tags=['vegetarian'],
                        base_servings=4, prep_minutes=5, cook_minutes=20)
        db.add(recipe); db.flush()
        db.add(RecipeIngredient(recipe_id=recipe.id, position=0, name='Rice', quantity=200, unit='g'))
        recipe_id = recipe.id
        db.commit()
    response = home.put(meal_path(home), json={'guest_count': 8, 'is_party': True,
                                              'serving_time': '19:00', 'dietary_rule': 'Vegetarian'})
    assert response.status_code == 200, response.text
    response = cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipe_id]})
    assert response.status_code == 200, response.text
    pantry(cook, quantity='0.25', unit='kg')
    return home, cook, recipe_id


def test_isolated_saturday_600_required_350_shortage_and_repeat_reads(rice_party):
    home, cook, recipe_id = rice_party
    before_stock = cook.get(base(cook) + '/pantry').json()
    for _ in range(3):
        for client in (home, cook):
            meal = client.get(meal_path(client)).json()
            assert meal['portions'] == 12
            assert meal['menu'][0]['ingredients'][0]['quantity'] == '600'
            rice = item(groceries(client, focus=True), 'uncooked rice')
            assert (rice['total_needed'], rice['stock_covered'], rice['remaining_to_buy']) == ('600', '250', '350')
        assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipe_id]}).status_code == 200
    usage = cook.get(meal_path(cook) + '/completion').json()['usage']
    assert usage == [{'ingredient': 'uncooked rice', 'unit': 'g', 'quantity': '600'}]
    assert cook.get(base(cook) + '/pantry').json() == before_stock


def test_ai_preview_and_confirmation_share_manual_shortage(rice_party, model):
    _, cook, _ = rice_party
    pantry(cook, quantity=None, state='needs_check')
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'measured', 'ingredient': 'rice', 'quantity': '250', 'unit': 'g'}]},
                   'I measured 250 g of rice.', 'pantry')
    assert draft['status'] == 'preview'
    proposed = item(draft['preview']['groceries_after'], 'uncooked rice')
    assert (proposed['total_needed'], proposed['remaining_to_buy']) == ('600', '350')
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] is None
    assert confirm(cook, draft).status_code == 200
    assert confirm(cook, draft).status_code == 200
    actual = item(groceries(cook), 'uncooked rice')
    assert actual['remaining_to_buy'] == proposed['remaining_to_buy']
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] == '250'


def test_narrow_window_keeps_friday_stock_claim(demo):
    home, cook, _ = demo
    pantry(cook)
    combined = item(groceries(cook, focus=True), 'uncooked rice')
    for client in (home, cook):
        for suffix in ('/groceries', f'/meals/{SATURDAY}/dinner/ingredients'):
            response = client.get(base(client) + suffix, params={'start': SATURDAY, 'end': SATURDAY})
            assert response.status_code == 200, response.text
            plan = response.json()
            assert plan['allocation_start'] == FRIDAY
            rice = item(plan, 'uncooked rice')
            assert (rice['total_needed'], rice['stock_covered'], rice['remaining_to_buy']) == ('900', '350', '550')
            assert rice['remaining_to_buy'] == combined['remaining_to_buy']


def test_canonical_repeats_fractional_units_and_missing_conversions():
    meal = {'portions': 12, 'menu': [{'id': 1, 'name': 'Rice dish', 'ingredients': [
        {'name': 'Rice', 'unit': 'kg', 'quantity': '0.125'},
        {'name': 'Uncooked rice', 'unit': 'g', 'quantity': '0.5'},
        {'name': 'Rice', 'unit': 'cups', 'quantity': '1.25'},
    ]}]}
    with localcontext() as context:
        context.prec = 4  # Caller precision must not round kitchen arithmetic.
        totals = meal_requirements(meal)
    assert totals['uncooked rice', 'g']['quantity'] == Decimal('125.5')
    assert totals['uncooked rice', 'cups']['quantity'] == Decimal('1.25')
    assert len(dish_requirements(meal['menu'])) == 2
    assert requirements(meal)['uncooked rice', 'g']['quantity'] == Decimal('125.5')


def test_conflicting_hard_rules_require_household_resolution(rice_party):
    home, cook, recipe_id = rice_party
    rule = {'description': 'Non-vegetarian dinner required', 'category': 'dietary', 'strictness': 'required',
            'schedule': 'date', 'applies_on': SATURDAY, 'meal_slots': ['dinner']}
    created = home.post(base(home) + '/rules', json=rule)
    assert created.status_code == 201
    for client in (home, cook):
        meal = client.get(meal_path(client)).json()
        assert meal['needs_review'] and meal['menu'][0]['needs_review']
        assert 'household must resolve' in meal['menu_conflicts'][0]['message']
    response = cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipe_id]})
    assert response.status_code == 422 and 'Conflicting mandatory' in response.json()['detail']
    assert cook.get(meal_path(cook)).json()['menu'][0]['id'] == recipe_id
    assert home.delete(base(home) + '/rules/' + str(created.json()['id'])).status_code == 204
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipe_id]}).status_code == 200


def test_preferences_do_not_override_date_rule(rice_party):
    home, cook, recipe_id = rice_party
    assert home.post(base(home) + '/rules', json={'description': 'Organic ingredients', 'category': 'grocery',
                                                'strictness': 'preferred'}).status_code == 201
    assert home.post(base(home) + '/rules', json={'description': 'Vegetarian Saturday', 'category': 'dietary',
                                                'strictness': 'required', 'schedule': 'date', 'applies_on': SATURDAY,
                                                'required_tags': ['vegetarian']}).status_code == 201
    recipes = cook.get(base(cook) + '/recipes').json()
    chicken = next(row['id'] for row in recipes if row['slug'] == 'chicken-curry')
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [chicken]}).status_code == 422
    assert cook.get(meal_path(cook)).json()['menu'][0]['id'] == recipe_id
    rice = item(groceries(cook), 'uncooked rice')
    assert any(rule['description'] == 'Organic ingredients' for rule in rice['grocery_choices'])
