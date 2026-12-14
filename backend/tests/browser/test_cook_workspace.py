"""Cook workspace using real React, persisted API actions and synthetic data."""
from playwright.sync_api import expect
from test_daily_plan import seed_day, DAY
from test_journey import sign_in, show_day, dinner, capture


def test_cook_check_request_receipt_and_cooking_progress(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner'); sign_in(cook, browser_app, 'cook')
    base = seed_day(browser_app, owner, cook, 'party')
    show_day(cook, DAY)
    cook.set_viewport_size({'width': 390, 'height': 844})
    card = dinner(cook)
    expect(card).to_contain_text('12 people')
    expect(card).to_contain_text('Vegetarian only')
    card.get_by_role('button', name='Check ingredients', exact=True).click()
    rice = card.locator('.cook-ingredient').filter(has=cook.get_by_role('heading', name='Uncooked rice', exact=True))
    rice.get_by_role('button', name='Partial / quantity', exact=True).click()
    rice.get_by_label('Total usable quantity on hand (g)', exact=True).fill('500')
    rice.get_by_role('button', name='Save quantity', exact=True).click()
    expect(rice).to_contain_text('400 g to buy')
    capture(cook, 'cook-ingredient-check')
    card.get_by_role('button', name='Open this meal\u2019s groceries', exact=True).click()
    cook.get_by_label('Ingredient checklist', exact=True).select_option('all')
    request = cook.locator('.grocery-request')
    request.locator('.request-ingredient').filter(has_text='Uncooked rice').get_by_role('checkbox').check()
    request.get_by_label('Quoted/actual line cost for Uncooked rice (INR)', exact=True).fill('100')
    request.get_by_role('button', name='Send grocery request', exact=True).click()
    expect(cook.locator('.purchase-card')).to_contain_text('Pending approval')
    owner.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='My Cook', exact=True).click()
    owner.get_by_role('button', name='Approve purchase amount', exact=True).click()
    cook.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(cook.locator('.purchase-card')).to_contain_text('Approved to record')
    cook.get_by_role('button', name='Record externally placed purchase', exact=True).click()
    delivery = cook.locator('.incoming-orders article').filter(has_text='uncooked rice')
    with cook.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/receipts')) as received:
        delivery.get_by_role('button', name='Confirm delivery', exact=True).click()
    response = received.value
    assert response.status == 200, response.text()
    assert cook.context.request.post(response.url, data=response.request.post_data_json).status in (200, 201)
    stock = cook.context.request.get(base + '/pantry').json()
    assert next(r for r in stock if r['ingredient_key'] == 'uncooked rice')['quantity'] == '900'
    expect(cook.locator('.purchase-card')).to_contain_text('Received')
    show_day(cook, DAY)
    card.get_by_role('button', name='Start cooking', exact=True).click()
    expect(card.get_by_text('Cooking', exact=True)).to_be_visible()
    owner.reload(); show_day(owner, DAY)
    expect(dinner(owner).get_by_text('Cooking', exact=True)).to_be_visible()
    cook.reload(); show_day(cook, DAY)
    expect(card.get_by_text('Cooking', exact=True)).to_be_visible()
    card.get_by_role('button', name='Mark completed', exact=True).click()
    expect(card.get_by_text('Completed', exact=True)).to_be_visible()
    assert cook.evaluate('document.documentElement.scrollWidth <= innerWidth')


def test_upcoming_requests_and_profile_keep_active_household(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner'); sign_in(cook, browser_app, 'cook')
    nav = cook.get_by_role('navigation', name='Kitchen screens')
    nav.get_by_role('button', name='Upcoming', exact=True).click()
    expect(cook.locator('.upcoming-day')).to_have_count(7)
    cook.locator('.upcoming-day').first.get_by_role('button', name='View dinner', exact=True).click()
    expect(cook.get_by_label('View date', exact=True)).to_have_value('2026-12-04')
    nav.get_by_role('button', name='Requests', exact=True).click()
    expect(cook.get_by_role('heading', name='Requests', exact=True)).to_be_visible()
    nav.get_by_role('button', name='Settings', exact=True).click()
    expect(cook.locator('.cook-settings')).to_contain_text('Test Cook')
    expect(cook.get_by_role('button', name=browser_app['name'] + ' · Active', exact=True)).to_be_visible()
