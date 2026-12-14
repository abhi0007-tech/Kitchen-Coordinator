"""Complete MVP handoff through built React, real FastAPI/PG and fake LLM."""
from playwright.sync_api import expect
from app.ai.dependencies import get_ai_model
from app.main import app
from test_journey import sign_in, show_day, dinner, capture


class KitchenModel:
    mode = 'stub'

    def __init__(self):
        self.planning = []

    def complete(self, schema, instructions, payload):
        if schema.__name__ == 'DishIdeas':
            meal = payload['planning']['meals'][0]
            self.planning.append(meal)
            rice = next(r for r in meal['candidates'] if r['slug'] == 'jeera-rice')
            options = [rice] + [r for r in meal['candidates'] if r['id'] != rice['id']][:2]
            return schema(choices=[{'recipe_id': r['id'], 'reason': 'Vegetarian dinner for the confirmed diners.'}
                                   for r in options])
        if schema.__name__ == 'Extraction':
            return schema(menu_requests=[{'date_text': '2026-12-05', 'slot': 'dinner'}])
        assert schema.__name__ == 'MenuOutput'
        meal = payload['planning']['meals'][0]
        self.planning.append(meal)
        ids = {r['slug']: r['id'] for r in meal['candidates']}
        return schema(menus=[{'date_text': meal['meal_date'], 'slot': meal['slot'],
            'recipe_ids': [ids['dal-tadka'], ids['jeera-rice']],
            'reason': 'Complementary vegetarian dal and rice courses for the confirmed occasion.'}])


def test_personalized_dinner_shopping_receipt_and_occasion(browser_app, pages, monkeypatch):
    monkeypatch.setenv('AI_MODEL_MODE', 'demo')
    owner, cook = pages
    model = KitchenModel()
    app.dependency_overrides[get_ai_model] = lambda: model
    sign_in(owner, browser_app, 'owner'); sign_in(cook, browser_app, 'cook')
    base = f'{browser_app["url"]}/api/households/{browser_app["household_id"]}'
    # The assigned purchaser can be either role; use household for this journey.
    nav = owner.get_by_role('navigation', name='Kitchen screens')
    nav.get_by_role('button', name='Settings', exact=True).click()
    owner.get_by_label('Who usually shops?', exact=True).select_option('household')
    owner.get_by_role('button', name='Save household settings', exact=True).click()
    expect(owner.get_by_text('Household settings saved.', exact=True)).to_be_visible()
    show_day(owner, '2026-12-04')
    card = dinner(owner)
    card.get_by_role('button', name='Suggest 3 dishes', exact=True).click()
    expect(card.locator('.idea-list')).to_contain_text('Jeera rice')
    assert len(model.planning[0]['attending_members']) == 4
    expect(card.locator('.idea-list button')).to_have_count(3)
    card.locator('.idea-list button').filter(has_text='Jeera rice').click()
    expect(card.get_by_role('button', name='Change dinner', exact=True)).to_be_visible()
    card.locator('.meal-attendance').get_by_role('checkbox').last.uncheck()
    expect(card).to_contain_text('3 people')
    owner.reload(); show_day(owner, '2026-12-04')
    expect(card).to_contain_text('3 people')
    show_day(cook, '2026-12-04')
    card = dinner(cook)
    expect(card).to_contain_text('Jeera rice')
    expect(card).to_contain_text('3 people')
    card.get_by_role('button', name='Check ingredients', exact=True).click()
    expect(card.locator('.saved-menu')).to_contain_text('225 g')
    rice = card.locator('.cook-ingredient').filter(has=cook.get_by_role('heading', name='Uncooked rice', exact=True))
    rice.get_by_role('button', name='Partial / quantity', exact=True).click()
    rice.get_by_label('Total usable quantity on hand (g)', exact=True).fill('100')
    rice.get_by_role('button', name='Save quantity', exact=True).click()
    expect(rice).to_contain_text('125 g to buy')
    card.get_by_role('button', name='Open this meal\u2019s groceries', exact=True).click()
    request = cook.locator('.grocery-request')
    request.locator('.request-ingredient').filter(has_text='Uncooked rice').get_by_role('checkbox').check()
    request.get_by_label('Quoted/actual line cost for Uncooked rice (INR)', exact=True).fill('50')
    request.get_by_role('button', name='Send grocery request', exact=True).click()
    expect(cook.locator('.purchase-card')).to_contain_text('Pending approval')
    nav.get_by_role('button', name='My Cook', exact=True).click()
    owner.get_by_role('button', name='Approve purchase amount', exact=True).click()
    with owner.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/record')) as placed:
        owner.get_by_role('button', name='Confirm externally placed purchase', exact=True).click()
    assert placed.value.status == 200
    assert owner.context.request.post(placed.value.url, data={}).status == 200
    owner.reload(); nav.get_by_role('button', name='My Cook', exact=True).click()
    expect(owner.locator('.purchase-row')).to_contain_text('recorded')
    cook.evaluate("window.dispatchEvent(new Event('focus'))")
    delivery = cook.locator('.incoming-orders article').filter(has_text='uncooked rice')
    with cook.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/receipts')) as received:
        delivery.get_by_role('button', name='Confirm delivery', exact=True).click()
    assert received.value.status == 200, received.value.text()
    assert cook.context.request.post(received.value.url, data=received.value.request.post_data_json).status == 200
    stock = cook.context.request.get(base + '/pantry').json()
    assert next(r for r in stock if r['ingredient_key'] == 'uncooked rice')['quantity'] == '225'
    cook.reload(); show_day(cook, '2026-12-04')
    dinner(cook).get_by_role('button', name='Start cooking', exact=True).click()
    expect(dinner(cook).get_by_text('Cooking', exact=True)).to_be_visible()
    with cook.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/prepared')) as completed:
        dinner(cook).get_by_role('button', name='Mark completed', exact=True).click()
    assert cook.context.request.post(completed.value.url, data=completed.value.request.post_data_json).status == 200
    owner.reload(); show_day(owner, '2026-12-04')
    expect(dinner(owner).get_by_text('Prepared', exact=True)).to_be_visible()
    # Existing LangGraph produces a multi-dish draft; only confirmation saves it.
    nav.get_by_role('button', name='Calendar', exact=True).click()
    owner.get_by_label('Month', exact=True).fill('2026-12')
    owner.get_by_role('button', name='Saturday, 5 December', exact=True).click()
    owner.get_by_role('button', name='Add event', exact=True).click()
    owner.get_by_label('Event', exact=True).select_option('occasion')
    owner.get_by_label('Guests in addition to household members', exact=True).fill('8')
    owner.get_by_role('button', name='Save event', exact=True).click()
    occasion = owner.locator('.occasion-menu')
    occasion.get_by_role('button', name='Review request', exact=True).click()
    expect(occasion.get_by_role('button', name='Confirm displayed changes', exact=True)).to_be_visible()
    path = base + '/meals/2026-12-05/dinner'
    assert owner.context.request.get(path).json()['menu'] == []
    assert model.planning[-1]['portions'] == 12
    assert model.planning[-1]['is_party'] and len(model.planning[-1]['attending_members']) == 4
    occasion.get_by_role('button', name='Confirm displayed changes', exact=True).click()
    owner.reload(); show_day(owner, '2026-12-05')
    expect(dinner(owner)).to_contain_text('Dal tadka and Jeera rice')
    cook.reload(); show_day(cook, '2026-12-05')
    expect(dinner(cook)).to_contain_text('12 people')
    expect(dinner(cook)).to_contain_text('Dal tadka and Jeera rice')
    dinner(cook).get_by_role('button', name='Check ingredients', exact=True).click()
    expect(dinner(cook).locator('.saved-menu')).to_contain_text('600 g')
    expect(dinner(cook).locator('.saved-menu')).to_contain_text('900 g')
    capture(cook, 'mvp-integrated-occasion')
