"""Submission UI through built React, real API and disposable household data."""
from playwright.sync_api import expect
from app.ai.dependencies import get_ai_model
from app.demo.model import DemoModel
from app.main import app
from test_journey import sign_in, show_day, capture
from uuid import uuid4


def test_today_attendance_three_ideas_and_shared_cook_plan(browser_app, pages):
    owner, cook = pages
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    owner.set_viewport_size({'width': 1440, 'height': 1000})
    sign_in(owner, browser_app, 'owner')
    expect(owner.get_by_label('View date', exact=True)).to_have_value('2026-12-03')
    cards = owner.locator('.simple-meal')
    assert len({round(card.bounding_box()['y']) for card in cards.all()}) == 1
    owner.get_by_role('button', name='Tomorrow', exact=True).click()
    expect(owner.get_by_label('View date', exact=True)).to_have_value('2026-12-04')
    expect(owner.locator('.simple-meal.is-upcoming')).to_have_count(1)
    breakfast = owner.get_by_role('article', name='Breakfast plan', exact=True)
    breakfast.get_by_role('button', name='Suggest 3 dishes', exact=True).click()
    expect(breakfast.locator('.idea-list button')).to_have_count(3)
    chosen = breakfast.locator('.idea-list strong').first.inner_text()
    breakfast.locator('.idea-list button').first.click()
    expect(breakfast.get_by_role('heading', name=chosen, exact=True)).to_be_visible()
    attendance = breakfast.locator('.meal-attendance')
    for index in range(4):
        attendance.get_by_role('checkbox').nth(index).uncheck()
        expect(attendance.get_by_role('checkbox').nth(index)).not_to_be_checked()
    expect(breakfast.get_by_role('heading', name='No meal needed', exact=True)).to_be_visible()
    attendance.get_by_role('checkbox').first.check()
    expect(breakfast).to_contain_text('1 person')
    capture(owner, 'submission-household-home')
    sign_in(cook, browser_app, 'cook'); show_day(cook, '2026-12-04')
    cook_breakfast = cook.get_by_role('article', name='Breakfast plan', exact=True)
    expect(cook_breakfast).to_contain_text(chosen)
    expect(cook_breakfast).to_contain_text('1 person')
    capture(cook, 'submission-cook-plan')


def test_monthly_party_settings_and_my_cook(browser_app, pages, monkeypatch):
    owner, _ = pages
    monkeypatch.setenv('AI_MODEL_MODE', 'demo')
    class CatalogIdModel(DemoModel):
        def complete(self, schema, instructions, payload):
            result = super().complete(schema, instructions, payload)
            if schema.__name__ == 'MenuOutput':
                ids = {r['slug']: r['id'] for meal in payload['planning']['meals'] for r in meal['candidates']}
                return schema(menus=[{**row.model_dump(exclude={'recipe_names', 'recipe_ids'}),
                    'recipe_ids': [ids[name] for name in row.recipe_names]} for row in result.menus])
            return result
    app.dependency_overrides[get_ai_model] = lambda: CatalogIdModel()
    sign_in(owner, browser_app, 'owner')
    nav = owner.get_by_role('navigation', name='Kitchen screens')
    nav.get_by_role('button', name='Calendar', exact=True).click()
    owner.get_by_label('Month', exact=True).fill('2026-12')
    owner.get_by_role('button', name='Saturday, 5 December', exact=True).click()
    expect(owner.locator('.calendar-summary')).to_contain_text('Dinner')
    owner.get_by_role('button', name='Add event', exact=True).click()
    owner.get_by_label('Event', exact=True).select_option('occasion')
    owner.get_by_label('Guests in addition to household members', exact=True).fill('8')
    owner.get_by_role('button', name='Save event', exact=True).click()
    expect(owner.locator('.calendar-summary')).to_contain_text('12 people')
    expect(owner.locator('.occasion-menu')).to_contain_text('12 people')
    occasion = owner.locator('.occasion-menu')
    occasion.get_by_role('button', name='Review request', exact=True).click()
    expect(occasion.get_by_role('button', name='Confirm displayed changes', exact=True)).to_be_visible()
    expect(owner.locator('.calendar-summary')).to_contain_text('Menu pending')
    occasion.get_by_role('button', name='Edit dishes', exact=True).click()
    occasion.locator('.draft-editor').get_by_role('checkbox', name='Jeera rice', exact=True).uncheck()
    occasion.get_by_role('button', name='Update review', exact=True).click()
    occasion.get_by_role('button', name='Confirm displayed changes', exact=True).click()
    expect(owner.locator('.calendar-summary')).to_contain_text('Dal tadka')
    capture(owner, 'submission-calendar')
    owner.get_by_role('button', name='View dinner', exact=True).click()
    expect(owner.get_by_label('View date', exact=True)).to_have_value('2026-12-05')
    expect(owner.get_by_role('article', name='Dinner plan', exact=True)).to_contain_text('12 people')
    nav.get_by_role('button', name='Calendar', exact=True).click()
    expect(owner.get_by_role('button', name='Saturday, 5 December', exact=True)).to_have_attribute('aria-pressed', 'true')
    nav.get_by_role('button', name='My Cook', exact=True).click()
    expect(owner.locator('.connected-cook')).to_contain_text('Test Cook')
    expect(owner.get_by_role('heading', name='Grocery approvals', exact=True)).to_be_visible()
    capture(owner, 'submission-my-cook')
    nav.get_by_role('button', name='Settings', exact=True).click()
    expect(owner.locator('.member-list li')).to_have_count(4)
    owner.locator('.household-settings > form').get_by_label('breakfast', exact=True).fill('08:30')
    owner.get_by_label('Who usually shops?', exact=True).select_option('household')
    owner.get_by_role('button', name='Save household settings', exact=True).click()
    expect(owner.get_by_text('Household settings saved.', exact=True)).to_be_visible()
    owner.reload(); nav.get_by_role('button', name='Settings', exact=True).click()
    expect(owner.locator('.household-settings > form').get_by_label('breakfast', exact=True)).to_have_value('08:30')
    expect(owner.get_by_label('Who usually shops?', exact=True)).to_have_value('household')
    capture(owner, 'submission-settings')


def test_grocery_notification_owner_approval_and_external_purchase(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner'); sign_in(cook, browser_app, 'cook')
    base = f'{browser_app["url"]}/api/households/{browser_app["household_id"]}'
    response = cook.context.request.post(base + '/purchases', data={'client_key': str(uuid4()),
        'lines': [{'ingredient': 'rice', 'quantity': '300', 'unit': 'g', 'actual_cost': '100',
                   'expected_arrival': '2026-12-05T17:00'}]})
    assert response.status == 201, response.text()
    purchase = response.json()
    owner.evaluate("window.dispatchEvent(new Event('focus'))")
    owner.get_by_role('button', name='Review groceries', exact=True).click()
    expect(owner.get_by_role('heading', name='My Cook', exact=True)).to_be_visible()
    owner.get_by_role('button', name='Approve purchase amount', exact=True).click()
    expect(owner.get_by_text('Grocery purchase approved. Your cook can record it once placed.', exact=True)).to_be_visible()
    approved = owner.context.request.get(base + '/purchases').json()[0]
    assert approved['approval_required'] == [] and approved['committed_at'] is None
    cook.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Groceries', exact=True).click()
    cook.locator('details > summary').filter(has_text='Purchases & deliveries').click()
    cook.get_by_role('button', name='Record externally placed purchase', exact=True).click()
    expect(cook.get_by_text('External purchase recorded once. Incoming coverage updated.', exact=True)).to_be_visible()
    # Retrying the same recorded purchase cannot create another incoming line.
    assert cook.context.request.post(base + f'/purchases/{purchase["id"]}/record', data={}).status == 200
    lines = cook.context.request.get(base + '/orders').json()
    assert len([line for line in lines if line['purchase_id'] == purchase['id']]) == 1
