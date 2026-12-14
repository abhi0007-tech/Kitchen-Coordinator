"""Stubbed structured models, the real LangGraph, PostgreSQL, and manual APIs."""
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.dependencies import get_ai_model
from app.integrations.llm import ModelUnavailable
from app.ai.schemas import Extraction, MenuOutput
from app.main import app
from app.features.households.models import Membership
from app.ai.models import AssistantDraft
from app.features.households.models import Diner, User
from app.core.clock import current_time
from test_groceries import demo, base, meal_path, groceries, item, pantry, order, FRIDAY, SATURDAY

THURSDAY = datetime(2026, 12, 3, 8, tzinfo=timezone.utc)


class ScriptedModel:
    mode = 'stub'

    def __init__(self):
        self.responses, self.calls = [], []

    def complete(self, schema, instructions, payload):
        self.calls.append((schema, instructions, deepcopy(payload)))
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return schema.model_validate(value)


@pytest.fixture
def model(clients):
    instance = ScriptedModel()
    app.dependency_overrides[get_ai_model] = lambda: instance
    app.dependency_overrides[current_time] = lambda: THURSDAY
    return instance


def assistant(client):
    return base(client) + '/assistant'


def ask(client, model, output, message='Please update this meal.', surface='calendar', day=SATURDAY):
    model.responses.append(output)
    payload = {'client_key': str(uuid4()), 'message': message,
               'context': {'surface': surface, 'meal_date': day, 'slot': 'dinner'}}
    response = client.post(assistant(client) + '/drafts', json=payload)
    assert response.status_code == 201, response.text
    return response.json(), payload


def confirm(client, draft):
    return client.post(f'{assistant(client)}/drafts/{draft["id"]}/confirm', json={'version': draft['version']})


def answer(client, model, draft, output, text):
    model.responses.append(output)
    payload = {'client_key': str(uuid4()), 'version': draft['version'], 'message': text}
    response = client.post(f'{assistant(client)}/drafts/{draft["id"]}/reply', json=payload)
    assert response.status_code == 200, response.text
    return response.json(), payload


def test_thursday_two_meal_request_atomic_confirmation(clients, model):
    home = clients['household']
    extraction = {'meals': [
        {'date_text': 'Friday', 'absent_names': ['I', 'Rahul']},
        {'date_text': 'Saturday', 'count': 8, 'count_kind': 'additional', 'serving_time': '19:00',
         'dietary_rule': 'Vegetarian', 'dietary_tags': ['vegetarian'], 'budget': '3000'}]}
    draft, payload = ask(home, model, extraction, 'Rahul and I are out Friday dinner. Add eight guests Saturday dinner at 7 PM, vegetarian, budget ₹3,000.')
    assert draft['status'] == 'preview' and draft['anchor_date'] == '2026-12-03'
    changes = {m['date']: m for m in draft['preview']['meals']}
    assert changes[FRIDAY]['before']['portions'] == 4 and changes[FRIDAY]['after']['portions'] == 2
    assert changes[SATURDAY]['after']['portions'] == 12 and changes[SATURDAY]['budget_after'] == '3000.00'
    for day in (FRIDAY, SATURDAY):
        assert home.get(meal_path(home, day)).json()['portions'] == 4
    assert home.post(assistant(home) + '/drafts', json=payload).json()['id'] == draft['id']
    assert confirm(home, draft).status_code == 200
    assert home.get(meal_path(home, FRIDAY)).json()['portions'] == 2
    assert home.get(meal_path(home)).json()['portions'] == 12
    assert confirm(home, draft).status_code == 200
    assert clients['cook'].get(meal_path(clients['cook'])).json()['portions'] == 12


def test_ambiguous_eight_total_retains_other_meal(clients, model):
    home = clients['household']
    output = {'meals': [{'date_text': 'Friday', 'absent_names': ['I', 'Rahul']},
                        {'date_text': 'Saturday', 'count': 8, 'count_kind': 'additional'}]}
    draft, _ = ask(home, model, output, 'Rahul and I are out Friday. Eight people for Saturday dinner.')
    assert draft['status'] == 'clarifying' and 'total diners' in draft['question']
    assert len(draft['intent']['meals']) == 2
    result, _ = answer(home, model, draft, {'meals': [{'date_text': SATURDAY, 'count': 8, 'count_kind': 'total'}]}, 'eight total')
    assert result['status'] == 'preview', result
    changes = {m['date']: m['after']['portions'] for m in result['preview']['meals']}
    assert changes == {FRIDAY: 2, SATURDAY: 8}
    assert confirm(home, result).status_code == 200


def test_validated_vegetarian_menu_prices_scaling_schedule_and_review(clients, model):
    home, cook = clients['household'], clients['cook']
    assert home.put(meal_path(home), json={'guest_count': 8, 'is_party': True, 'serving_time': '19:00', 'dietary_rule': 'Vegetarian'}).status_code == 200
    model.responses.extend([
        {'menu_requests': [{'date_text': 'Saturday', 'slot': 'dinner', 'desired_servings': 12, 'dietary_tags': ['vegetarian']}]},
        {'menus': [{'date_text': SATURDAY, 'slot': 'dinner', 'recipe_names': ['dal-tadka', 'jeera-rice'], 'reason': 'Both dishes are vegetarian and serve the party.'}]}])
    payload = {'client_key': str(uuid4()), 'message': 'Suggest a vegetarian menu for 12 Saturday dinner.',
               'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}}
    response = cook.post(assistant(cook) + '/drafts', json=payload)
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['steps'] == ['Household Request Agent', 'Meal Planning Agent']
    eligible = model.calls[-1][2]['planning']['meals'][0]['candidates']
    catalog = cook.get(base(cook) + '/recipes').json()
    assert {r['id'] for r in eligible} == {r['id'] for r in catalog
                                         if 'vegetarian' in r['dietary_tags'] and 'dinner' in r['meal_slots']}
    after = draft['preview']['meals'][0]['after']
    catalog = cook.get(base(cook) + '/recipes').json()
    assert all(r['id'] in {r['id'] for r in catalog} for r in after['menu'])
    assert after['menu'][0]['ingredients'][0]['quantity'] == '600'
    assert after['menu'][1]['ingredients'][0]['quantity'] == '900'
    assert after['menu'][1]['ingredients'][1]['quantity'] == '6'
    assert [t['estimated_start'][11:16] for t in after['cooking_tasks']] == ['17:55', '18:35']
    assert draft['preview']['party_reviews'][0]['missing_prices']
    assert home.get(meal_path(home)).json()['menu'] == []
    assert confirm(cook, draft).status_code == 200
    assert home.get(meal_path(home)).json()['menu'] == cook.get(meal_path(cook)).json()['menu']
    assert home.get(meal_path(home) + '/party').json()['status'] == 'needs_review'


def test_measured_balance_equals_manual_and_confirmation_retries(demo, model):
    home, cook, _ = demo
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'measured', 'ingredient': 'rice', 'quantity': '500', 'unit': 'g'}]},
                   'I checked the container and there is 500 g of rice left.', 'pantry')
    assert draft['steps'] == ['Pantry & Grocery Agent']
    assert cook.get(base(cook) + '/pantry').json() == []
    assert draft['preview']['pantry'][0]['after']['quantity'] == '500'
    assert confirm(cook, draft).status_code == 200
    before = groceries(cook)
    assert item(before, 'uncooked rice')['remaining_to_buy'] == '550'
    assert confirm(cook, draft).status_code == 200
    pantry(cook, quantity='500')
    assert groceries(cook) == before
    assert groceries(cook) == groceries(home)


def test_missing_unit_one_question_then_retained_quantity(demo, model):
    _, cook, _ = demo
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'measured', 'ingredient': 'rice', 'quantity': '500'}]},
                   'There is 500 rice left.', 'pantry')
    assert draft['status'] == 'clarifying' and 'unit' in draft['question']
    updated, _ = answer(cook, model, draft, {'pantry': [{'kind': 'measured', 'ingredient': 'rice', 'unit': 'g'}]}, 'grams')
    assert updated['status'] == 'preview' and updated['preview']['pantry'][0]['after']['quantity'] == '500'


def test_meal_only_coverage_no_tomorrow_leftovers_and_increase_rechecks(clients, model):
    home, cook = clients['household'], clients['cook']
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 5, 8, tzinfo=timezone.utc)
    recipes = cook.get(base(cook) + '/recipes').json()
    rice_id = next(r['id'] for r in recipes if r['slug'] == 'jeera-rice')
    for day, guests in [(SATURDAY, 8), ('2026-12-06', 0)]:
        assert home.put(meal_path(home, day), json={'guest_count': guests, 'serving_time': '19:00'}).status_code == 200
        assert cook.put(meal_path(cook, day) + '/menu', json={'recipe_ids': [rice_id]}).status_code == 200
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'coverage', 'ingredient': 'rice', 'date_text': 'tonight'}]},
                   "There's enough rice for tonight.", 'pantry')
    assert draft['status'] == 'preview', draft
    assert confirm(cook, draft).status_code == 200
    assert cook.get(base(cook) + '/pantry').json() == []
    response = cook.get(base(cook) + '/groceries?start=2026-12-05&end=2026-12-06').json()
    rice = item(response, 'uncooked rice')
    assert rice['meal_coverage'] == '900' and rice['remaining_to_buy'] == '300'
    assert rice['allocations'][1]['meal_coverage'] == '0' and rice['allocations'][1]['remaining_to_buy'] == '300'
    assert home.put(meal_path(home), json={'guest_count': 12, 'serving_time': '19:00'}).status_code == 200
    rice = item(cook.get(base(cook) + '/groceries?start=2026-12-05&end=2026-12-06').json(), 'uncooked rice')
    assert rice['needs_recheck'] and rice['meal_coverage'] == '0' and rice['remaining_to_buy'] == '1500'


def test_stale_two_meal_preview_rebases_and_requires_new_confirmation(clients, model):
    home = clients['household']
    draft, _ = ask(home, model, {'meals': [{'date_text': 'Friday', 'absent_names': ['I', 'Rahul']},
                                          {'date_text': 'Saturday', 'count': 8, 'count_kind': 'additional'}]})
    assert home.put(meal_path(home), json={'guest_count': 6}).status_code == 200
    stale = confirm(home, draft)
    assert stale.status_code == 409, stale.text
    current = stale.json()['detail']['current']
    assert current['version'] != draft['version']
    saturday = next(m for m in current['preview']['meals'] if m['date'] == SATURDAY)
    assert (saturday['before']['portions'], saturday['after']['portions']) == (10, 12)
    assert home.get(meal_path(home, FRIDAY)).json()['portions'] == 4
    assert home.get(meal_path(home)).json()['portions'] == 10
    assert confirm(home, current).status_code == 200
    assert home.get(meal_path(home, FRIDAY)).json()['portions'] == 2
    assert home.get(meal_path(home)).json()['portions'] == 12


def test_discarded_draft_does_not_change_kitchen_and_is_private(clients, model):
    home, cook, other = clients['household'], clients['cook'], clients['other']
    draft, _ = ask(home, model, {'meals': [{'date_text': 'Friday', 'absent_names': ['I', 'Rahul']}]})
    path = f'{assistant(home)}/drafts/{draft["id"]}'
    assert cook.get(path).status_code == 404
    assert other.get(path).status_code == 404
    assert other.get(f'{assistant(other)}/drafts/{draft["id"]}').status_code == 404
    for suffix in ('confirm', 'discard', 'reply'):
        body = {'version': draft['version'], **({'client_key': str(uuid4()), 'message': 'change it'} if suffix == 'reply' else {})}
        assert cook.post(path + '/' + suffix, json=body).status_code == 404
        assert other.post(path + '/' + suffix, json=body).status_code == 404
    assert home.post(path + '/discard', json={'version': draft['version']}).status_code == 200
    assert home.post(path + '/discard', json={'version': draft['version']}).status_code == 200
    assert home.get(path).json()['status'] == 'discarded'
    assert home.get(assistant(home) + '/drafts').json() == []
    assert confirm(home, draft).status_code == 409
    assert home.get(meal_path(home, FRIDAY)).json()['portions'] == 4


def test_ambiguous_name_keeps_me_and_replaces_short_reference(clients, model, database):
    home = clients['household']
    with Session(database, join_transaction_mode='create_savepoint') as db:
        rahul = db.scalar(select(Diner).where(Diner.household_id == home.household_id, Diner.name == 'Rahul'))
        rahul.name = 'Rahul Sharma'
        db.add(Diner(household_id=home.household_id, name='Rahul Singh', meal_slots=['dinner']))
        db.commit()
    draft, _ = ask(home, model, {'meals': [{'date_text': 'Friday', 'absent_names': ['I', 'Rahul']}]})
    assert draft['status'] == 'clarifying' and 'Rahul Sharma' in draft['question'] and 'Rahul Singh' in draft['question']
    updated, _ = answer(home, model, draft, {'meals': [{'date_text': 'Friday', 'absent_names': ['Rahul Sharma']}]}, 'Rahul Sharma')
    assert updated['status'] == 'preview', updated
    assert updated['intent']['meals'][0]['absent_names'] == ['I', 'Rahul Sharma']
    assert updated['preview']['meals'][0]['after']['portions'] == 3


def test_delivery_observation_uses_receipt_flow_and_retry_once(demo, model):
    _, cook, _ = demo
    pantry(cook)
    incoming = order(cook)
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'receipt', 'ingredient': 'rice'}]}, 'The rice delivery just arrived.', 'pantry')
    assert draft['status'] == 'clarifying' and 'How much' in draft['question']
    updated, reply_payload = answer(cook, model, draft,
        {'pantry': [{'kind': 'receipt', 'ingredient': 'rice', 'order_reference': str(incoming['id']), 'quantity': '200', 'unit': 'g'}]}, '200 g from that rice order')
    assert updated['status'] == 'preview', updated
    assert updated['preview']['receipts'][0]['after']['outstanding_quantity'] == '100'
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] == '500'
    assert cook.post(f'{assistant(cook)}/drafts/{draft["id"]}/reply', json=reply_payload).json()['version'] == updated['version']
    assert confirm(cook, updated).status_code == 200
    assert confirm(cook, updated).status_code == 200
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] == '700'
    assert cook.get(base(cook) + '/orders').json()[0]['outstanding_quantity'] == '100'


def test_delivery_asks_order_when_more_than_one_candidate(demo, model):
    _, cook, _ = demo
    order(cook); order(cook)
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'receipt', 'ingredient': 'rice'}]}, 'The rice delivery arrived.', 'pantry')
    assert draft['status'] == 'clarifying' and 'Which existing' in draft['question']
    assert 'How much' not in draft['question']


def test_edit_proposed_values_without_another_model_call(clients, model):
    home = clients['household']
    draft, _ = ask(home, model, {'meals': [{'date_text': 'Saturday', 'count': 8, 'count_kind': 'additional'}]})
    edited = deepcopy(draft['intent']); edited['meals'][0]['count'] = 6
    response = home.patch(f'{assistant(home)}/drafts/{draft["id"]}', json={'version': draft['version'], 'intent': edited})
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated['preview']['meals'][0]['after']['portions'] == 10
    assert len(model.calls) == 1
    assert home.get(meal_path(home)).json()['portions'] == 4
    assert confirm(home, updated).status_code == 200
    assert home.get(meal_path(home)).json()['portions'] == 10


def test_permissions_checked_again_when_confirming(demo, model, database):
    _, cook, _ = demo
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'measured', 'ingredient': 'rice', 'quantity': '500', 'unit': 'g'}]}, surface='pantry')
    with Session(database, join_transaction_mode='create_savepoint') as db:
        user = db.scalar(select(User).where(User.email == 'cook@kitchen.demo'))
        db.get(Membership, (cook.household_id, user.id)).role = 'household'
        db.commit()
    assert confirm(cook, draft).status_code == 403
    assert cook.get(base(cook) + '/pantry').json() == []


def test_model_failure_does_not_save_any_kitchen_changes(clients, model):
    home = clients['household']
    model.responses.append(RuntimeError('secret provider key and raw error'))
    payload = {'client_key': str(uuid4()), 'message': '8 guests Saturday dinner', 'context': {'surface': 'calendar', 'slot': 'dinner'}}
    response = home.post(assistant(home) + '/drafts', json=payload)
    assert response.status_code == 503 and 'secret' not in response.text
    assert home.get(assistant(home) + '/drafts').json() == []
    assert home.get(meal_path(home)).json()['portions'] == 4
    assert home.put(meal_path(home), json={'guest_count': 1}).status_code == 200
    assert home.get('/api/health').status_code == 200


def test_failed_reply_retains_original_draft(demo, model):
    _, cook, _ = demo
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'measured', 'ingredient': 'rice', 'quantity': '500'}]}, surface='pantry')
    model.responses.append(ModelUnavailable('The model is unavailable.'))
    path = f'{assistant(cook)}/drafts/{draft["id"]}'
    response = cook.post(path + '/reply', json={'version': draft['version'], 'client_key': str(uuid4()), 'message': 'grams'})
    assert response.status_code == 503
    after = cook.get(path).json()
    assert after['version'] == draft['version'] and after['messages'] == draft['messages']
    assert cook.get(base(cook) + '/pantry').json() == []


@pytest.mark.parametrize('recipe', ['invented-recipe', 'chicken-curry'])
def test_hallucinated_or_conflicting_recipe_is_not_saved(demo, model, recipe):
    _, cook, _ = demo
    before = cook.get(meal_path(cook)).json()
    model.responses.extend([{'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner', 'dietary_tags': ['vegetarian']}]},
                            {'menus': [{'date_text': SATURDAY, 'slot': 'dinner', 'recipe_names': [recipe], 'reason': 'This should fit.'}]}])
    response = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()), 'message': 'Suggest vegetarian dishes.', 'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert response.status_code == 422
    assert cook.get(meal_path(cook)).json() == before


def test_household_menu_suggestion_saves_only_after_confirmation(demo, model):
    home, cook, _ = demo
    before = home.get(meal_path(home)).json()['menu']
    model.responses.extend([{'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner'}]},
                            {'menus': [{'date_text': SATURDAY, 'slot': 'dinner', 'recipe_names': ['aloo-gobi'], 'reason': 'A vegetarian alternative.'}]}])
    response = home.post(assistant(home) + '/drafts', json={'client_key': str(uuid4()), 'message': 'Suggest a vegetarian alternative.', 'context': {'surface': 'calendar', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['preview']['menus'][0]['apply'] is True
    assert cook.get(meal_path(cook)).json()['menu'] == before
    assert confirm(home, draft).status_code == 200
    assert [r['slug'] for r in cook.get(meal_path(cook)).json()['menu']] == ['aloo-gobi']


def test_unavailable_ingredient_proposes_reviewed_catalog_substitution(demo, model):
    _, cook, _ = demo
    model.responses.extend([{'pantry': [{'kind': 'empty', 'ingredient': 'rice'}],
                             'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner', 'unavailable_ingredients': ['rice']}]},
                            {'menus': [{'date_text': SATURDAY, 'slot': 'dinner', 'recipe_names': ['dal-tadka', 'aloo-gobi'], 'reason': 'Rice is unavailable; aloo gobi replaces the rice dish while keeping dinner vegetarian.'}]}])
    response = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()), 'message': 'Rice is out of stock. Suggest an alternative for this meal.', 'context': {'surface': 'pantry', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['steps'] == ['Pantry & Grocery Agent', 'Meal Planning Agent']
    candidates = model.calls[-1][2]['planning']['meals'][0]['candidates']
    assert 'jeera-rice' not in {r['slug'] for r in candidates}
    assert cook.get(meal_path(cook)).json()['menu'][1]['slug'] == 'jeera-rice'
    assert confirm(cook, draft).status_code == 200
    assert cook.get(meal_path(cook)).json()['menu'][1]['slug'] == 'aloo-gobi'


def test_stale_menu_now_conflicts_with_changed_diet_shows_current_records(clients, model):
    home, cook = clients['household'], clients['cook']
    assert home.put(meal_path(home), json={'serving_time': '19:00'}).status_code == 200
    model.responses.extend([{'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner'}]},
                            {'menus': [{'date_text': SATURDAY, 'slot': 'dinner', 'recipe_names': ['chicken-curry'], 'reason': 'A non-vegetarian dinner.'}]}])
    response = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()), 'message': 'Suggest chicken curry.', 'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert home.put(meal_path(home), json={'serving_time': '19:00', 'dietary_rule': 'Vegetarian'}).status_code == 200
    stale = confirm(cook, draft)
    assert stale.status_code == 409, stale.text
    current = stale.json()['detail']['current']
    assert current['status'] == 'clarifying' and current['preview']['current_meals'][0]['dietary_rule'] == 'Vegetarian'
    assert cook.get(meal_path(cook)).json()['menu'] == []


def test_confirmation_write_failure_rolls_back_both_meals(clients, model, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    home = clients['household']
    draft, _ = ask(home, model, {'meals': [{'date_text': 'Friday', 'absent_names': ['I', 'Rahul']},
                                          {'date_text': 'Saturday', 'count': 8, 'count_kind': 'additional'}]})
    def fail(db):
        db.flush()
        raise SQLAlchemyError('simulated commit failure')
    with monkeypatch.context() as patch:
        patch.setattr(Session, 'commit', fail)
        assert confirm(home, draft).status_code == 503
    for day in (FRIDAY, SATURDAY):
        assert home.get(meal_path(home, day)).json()['portions'] == 4
    assert home.get(f'{assistant(home)}/drafts/{draft["id"]}').json()['status'] == 'preview'
    assert confirm(home, draft).status_code == 200


def test_receipt_unknown_baseline_asks_one_question_and_keeps_receipt(demo, model):
    _, cook, _ = demo
    incoming = order(cook)
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'receipt', 'ingredient': 'rice', 'quantity': '200', 'unit': 'g', 'order_reference': str(incoming['id'])}]}, '200 g of rice arrived.', 'pantry')
    assert draft['status'] == 'clarifying' and 'before this delivery' in draft['question']
    updated, _ = answer(cook, model, draft, {'pantry': [{'kind': 'measured', 'ingredient': 'rice', 'quantity': '500', 'unit': 'g'}]}, 'There was 500 g on hand before delivery.')
    assert updated['status'] == 'preview', updated
    assert updated['preview']['pantry'][0]['after']['quantity'] == '700'
    assert len(updated['intent']['pantry']) == 2
    assert confirm(cook, updated).status_code == 200
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] == '700'


def test_only_coverage_replaces_old_precision_explicitly_in_preview(demo, model):
    home, cook, _ = demo
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 5, 8, tzinfo=timezone.utc)
    pantry(cook, quantity='500')
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'coverage', 'ingredient': 'rice', 'date_text': 'tonight'}]}, "There's enough rice for tonight.", 'pantry')
    assert draft['status'] == 'preview'
    assert draft['preview']['pantry'][0]['before']['quantity'] == '500'
    assert draft['preview']['pantry'][0]['after']['quantity'] is None
    assert confirm(cook, draft).status_code == 200
    assert cook.get(base(cook) + '/pantry').json()[0]['quantity'] is None
    rice = item(groceries(cook, focus=True), 'uncooked rice')
    assert rice['meal_coverage'] == '900' and rice['remaining_to_buy'] == '0'
    pantry(cook, quantity='1000')
    rice = item(groceries(cook), 'uncooked rice')
    assert rice['meal_coverage'] == '0' and not rice['needs_recheck']


def test_added_recipe_increases_water_requirement_and_rechecks_coverage(clients, model):
    home, cook = clients['household'], clients['cook']
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 5, 8, tzinfo=timezone.utc)
    recipes = {r['slug']: r['id'] for r in cook.get(base(cook) + '/recipes').json()}
    assert home.put(meal_path(home), json={'serving_time': '19:00'}).status_code == 200
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipes['jeera-rice']]}).status_code == 200
    draft, _ = ask(cook, model, {'pantry': [{'kind': 'coverage', 'ingredient': 'water', 'date_text': 'tonight'}]}, 'Enough water for tonight.', 'pantry')
    assert confirm(cook, draft).status_code == 200
    assert item(groceries(cook), 'water', 'ml')['meal_coverage'] == '600'
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [recipes['dal-tadka'], recipes['jeera-rice']]}).status_code == 200
    water = item(groceries(cook), 'water', 'ml')
    assert water['needs_recheck'] and water['meal_coverage'] == '0' and water['remaining_to_buy'] == '1400'


def test_provider_not_configured_manual_forms_still_work(clients, monkeypatch):
    from app.integrations.llm import ProviderModel
    monkeypatch.delenv('LLM_API_KEY', raising=False); monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setenv('AI_MODEL_MODE', 'provider')
    app.dependency_overrides[get_ai_model] = lambda: ProviderModel()
    home = clients['household']
    assert home.get(assistant(home) + '/config').json()['available'] is False
    response = home.post(assistant(home) + '/drafts', json={'client_key': str(uuid4()), 'message': 'Plan dinner.', 'context': {'surface': 'calendar'}})
    assert response.status_code == 503 and 'not configured' in response.json()['detail']
    assert home.put(meal_path(home), json={'guest_count': 2}).status_code == 200
    assert home.get(meal_path(home)).json()['portions'] == 6


def test_current_available_minutes_enforced(demo, model):
    _, cook, _ = demo
    model.responses.extend([{'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner', 'available_minutes': 45}]},
                            {'menus': [{'date_text': SATURDAY, 'slot': 'dinner', 'recipe_names': ['dal-tadka', 'jeera-rice'], 'reason': 'A quick meal.'}]}])
    response = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()), 'message': 'I have 45 minutes to cook.', 'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert response.status_code == 422 and '65 minutes' in response.json()['detail']


def test_ai_menu_preserves_owner_approval_flow(demo, model):
    from test_purchasing import approve_party, propose, record
    home, cook, _ = demo
    reviewed = approve_party(home, cook)
    model.responses.extend([{'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner'}]},
                            {'menus': [{'date_text': SATURDAY, 'slot': 'dinner', 'recipe_names': ['aloo-gobi', 'jeera-rice'], 'reason': 'Use a vegetable dish instead of dal.'}]}])
    response = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()), 'message': 'Suggest an alternative dish.', 'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft['preview']['party_reviews'][0]['status'] == 'needs_review'
    assert confirm(cook, draft).status_code == 200
    party = home.get(meal_path(home) + '/party').json()
    assert party['status'] == 'needs_review' and party['history'][0]['status'] == 'approved'
    purchase, _ = propose(cook, '50', reviewed['meal_id'])
    assert record(cook, purchase).status_code == 409
    assert cook.get(base(cook) + '/orders').json() == []


def test_two_simultaneous_receipt_confirmations_apply_once(test_engine):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app.ai.routes import message as create_draft, confirm as apply_draft
    from app.ai.schemas import MessageInput, ConfirmInput
    from app.features.households.models import Household
    from app.features.groceries.models import ExternalOrderLine, DeliveryReceipt
    from app.features.pantry.models import PantryBalance
    with Session(test_engine) as db:
        user = db.scalar(select(User).where(User.email == 'cook@kitchen.demo')); user_id = user.id
        house = Household(name='Concurrent assistant test'); db.add(house); db.flush(); household_id = house.id
        db.add(Membership(household_id=household_id, user_id=user_id, role='cook'))
        db.add(PantryBalance(household_id=household_id, ingredient_key='uncooked rice', unit='g', state='confirmed', quantity=500))
        order = ExternalOrderLine(household_id=household_id, client_key=str(uuid4()), ingredient_key='uncooked rice', unit='g', ordered_quantity=300, outstanding_quantity=300, status='outstanding')
        db.add(order); db.flush(); order_id = order.id; db.commit()
        model = ScriptedModel(); model.responses.append({'pantry': [{'kind': 'receipt', 'ingredient': 'rice', 'quantity': '200', 'unit': 'g', 'order_reference': str(order_id)}]})
        draft = create_draft(household_id, MessageInput(client_key=uuid4(), message='200 g of the rice order arrived.', context={'surface': 'pantry', 'meal_date': SATURDAY, 'slot': 'dinner'}), now=THURSDAY, user=user, db=db, model=model)
    barrier = Barrier(2)
    def submit(_):
        with Session(test_engine) as db:
            user = db.get(User, user_id); barrier.wait(timeout=10)
            return apply_draft(household_id, draft['id'], ConfirmInput(version=draft['version']), now=THURSDAY, user=user, db=db)['status']
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(submit, range(2))) == ['confirmed', 'confirmed']
    with Session(test_engine) as db:
        assert db.scalar(select(PantryBalance.quantity).where(PantryBalance.household_id == household_id)) == 700
        assert db.get(ExternalOrderLine, order_id).outstanding_quantity == 100
        assert len(db.scalars(select(DeliveryReceipt).where(DeliveryReceipt.household_id == household_id)).all()) == 1


@pytest.mark.parametrize('result', ['valid', 'invalid_json', 'refusal', 'http_error'])
def test_provider_adapter_structured_output_and_safe_failure(monkeypatch, result):
    import json
    import httpx
    from app.integrations.llm import ProviderModel
    captured = {}
    monkeypatch.setenv('LLM_API_KEY', 'test-key-that-must-not-appear-in-errors')
    monkeypatch.setenv('LLM_BASE_URL', 'https://api.openai.com/v1')
    monkeypatch.setenv('LLM_MODEL', 'configured-test-model')
    original = httpx.Client
    def handler(request):
        captured['json'] = json.loads(request.content)
        body = {'pantry': [{'kind': 'measured', 'ingredient': 'rice', 'quantity': '500', 'unit': 'g'}]}
        message = {'content': 'bad JSON' if result == 'invalid_json' else json.dumps(body), 'refusal': 'Refused' if result == 'refusal' else None}
        return httpx.Response(401 if result == 'http_error' else 200,
            json={'choices': [{'finish_reason': 'stop', 'message': message}]})
    def Client(**kwargs):
        assert kwargs['follow_redirects'] is False
        return original(transport=httpx.MockTransport(handler), **kwargs)
    monkeypatch.setattr('app.integrations.llm.httpx.Client', Client)
    if result == 'valid':
        assert ProviderModel().complete(Extraction, 'Return JSON', {}) .pantry[0].quantity == 500
        assert captured['json']['model'] == 'configured-test-model'
        assert captured['json']['response_format']['type'] == 'json_schema'
        assert captured['json']['store'] is False
    else:
        with pytest.raises(ModelUnavailable) as error:
            ProviderModel().complete(Extraction, 'Return JSON', {})
        assert 'test-key' not in str(error.value) and '401' not in str(error.value)
    assert captured['json']['model'] == 'configured-test-model'
