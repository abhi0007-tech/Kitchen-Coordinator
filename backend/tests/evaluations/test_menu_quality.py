"""The same synthetic quality examples with offline fixtures or an opt-in LLM.

Replay tests verify the examples and backend guardrails, not real-model quality.
Live tests run the actual LangGraph/API path, but never confirm their drafts.
"""

from decimal import Decimal
import json
from pathlib import Path
from uuid import uuid4

import pytest

from app.ai.dependencies import get_ai_model
from app.core.clock import current_time
from app.core.config import get_settings
from app.features.pantry.units import canonical
from app.features.recipes.ingredients import scale_ingredients
from app.integrations.llm import ProviderModel
from app.main import app
from test_assistant import ScriptedModel, THURSDAY
from test_groceries import base, meal_path, pantry, SATURDAY


CASES = json.loads(Path(__file__).with_name('menu_cases.json').read_text(encoding='utf-8'))


def exercise(case, clients, provider):
    owner, cook = clients['household'], clients['cook']
    app.dependency_overrides[current_time] = lambda: THURSDAY
    app.dependency_overrides[get_ai_model] = lambda: provider
    response = owner.put(meal_path(owner), json={'guest_count': 8, 'is_party': True,
                         'serving_time': '19:00', 'dietary_rule': 'Vegetarian', 'dietary_tags': ['vegetarian']})
    assert response.status_code == 200
    recipes = cook.get(base(cook) + '/recipes').json()
    if case['empty_pantry']:
        keys = {canonical(i['name'], i['unit'], Decimal(0))[:2]
                for r in recipes for i in r['ingredients']}
        for ingredient, unit in sorted(keys):
            pantry(cook, name=ingredient, unit=unit, quantity='0')
    if isinstance(provider, ScriptedModel):
        provider.responses.append(case['stub_extraction'])
        if case['stub_menu_slugs']:
            by_slug = {r['slug']: r['id'] for r in recipes}
            provider.responses.append({'menus': [{'date_text': 'Saturday', 'slot': 'dinner',
                'recipe_ids': [by_slug[s] for s in case['stub_menu_slugs']],
                'reason': 'These catalog dishes meet the vegetarian rule and the saved party headcount.'}]})
    paths = [meal_path(cook), base(cook) + '/pantry', base(cook) + '/orders', base(cook) + '/purchases']
    before = [cook.get(path).json() for path in paths]
    response = cook.post(base(cook) + '/assistant/drafts', json={'client_key': str(uuid4()),
        'message': case['message'], 'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert response.status_code == 201, f"{case['id']}: expected a usable draft, got HTTP {response.status_code}"
    result = response.json()
    assert result['status'] == case['expect'], f"{case['id']}: expected {case['expect']}, got {result['status']}"
    # Quality checks run through the real proposal resolver/calculations. No
    # draft confirmation, stock mutation, purchase, or paid external order.
    assert [cook.get(path).json() for path in paths] == before
    assert cook.get(base(cook) + '/recipes').json() == recipes
    if case['expect'] == 'clarifying':
        assert result['question'] and len(result['question']) <= 500
        assert not result['intent']['menus']
        if case['id'] == 'no-matching-recipe':
            assert 'No eligible catalog dish' in result['question']
    else:
        after = result['preview']['meals'][0]['after']
        assert after['portions'] == 12 and after['menu'] and after['schedule_status'] == 'ready'
        catalog = {r['id']: r for r in recipes}
        for dish in after['menu']:
            assert dish['id'] in catalog and 'vegetarian' in catalog[dish['id']]['dietary_tags']
            expected = scale_ingredients(catalog[dish['id']], 12)
            assert [i['quantity'] for i in dish['ingredients']] == [i['quantity'] for i in expected]
        assert all(task['estimated_start'] and task['estimated_finish'] for task in after['cooking_tasks'])
        assert all(menu['reason'] for menu in result['intent']['menus'])
        # No provider may invent the missing manual price estimates.
        assert result['preview']['party_reviews'][0]['missing_prices']
        if case['empty_pantry']:
            items = result['preview']['groceries_after']['items']
            assert items and all(i['stock_covered'] == '0' and i['orders_covered'] == '0' for i in items)
            assert all(i['remaining_to_buy'] == i['total_needed'] and not i['provisional'] for i in items)
    return result


@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
def test_quality_example_offline_replay(case, clients):
    exercise(case, clients, ScriptedModel())


@pytest.mark.live_model
@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
def test_quality_example_real_provider(case, clients):
    assert get_settings().provider_available, 'Set server-side LLM_API_KEY (or OPENAI_API_KEY) before opting in.'
    result = exercise(case, clients, ProviderModel())
    # Only synthetic reviewer data; provider metadata logs contain usage and
    # timing. No key, request headers, database URL, or real household notes.
    print(json.dumps({'example': case['id'], 'model': get_settings().llm_model,
        'status': result['status'], 'question': result['question'],
        'reasons': [menu['reason'] for menu in result['intent']['menus']],
        'human_review': case['review']}, ensure_ascii=True))
