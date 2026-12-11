"""Household breakfast choice -> cook review -> one shared saved menu."""
import re
from pathlib import Path
from tempfile import gettempdir
from playwright.sync_api import expect

from test_journey import sign_in


def capture(page, name):
    directory = Path(gettempdir()) / 'sidebar-review'
    directory.mkdir(exist_ok=True)
    for width in [1280, 390]:
        page.set_viewport_size({'width': width, 'height': 844})
        page.evaluate('scrollTo(0, 0)')
        page.screenshot(path=str(directory / f'{name}-{width}.png'), full_page=True)
    page.set_viewport_size({'width': 390, 'height': 844})


def test_breakfast_request_defaults_and_cook_acceptance(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    sign_in(cook, browser_app, 'cook', open_cook_schedule=False)
    capture(owner, 'household-today')
    breakfast = owner.get_by_role('article', name='Breakfast plan', exact=True)
    expect(breakfast).to_contain_text('8:00 AM')
    owner.get_by_role('navigation', name='Choose a meal', exact=True).get_by_role('button', name='Breakfast', exact=True).click()
    expect(owner.get_by_role('heading', name='What would you like for breakfast?')).to_be_visible()
    owner.get_by_label('Find a dish', exact=True).fill('poha')
    owner.get_by_role('checkbox', name=re.compile('Vegetable poha')).check()
    capture(owner, 'breakfast-options')
    owner.get_by_role('button', name='Send dish request to cook').click()
    expect(owner.get_by_role('status').filter(has_text='Dish request sent')).to_be_visible()
    expect(owner.locator('#plan-detail-title')).to_have_text('Menu pending')
    owner.reload()
    owner.get_by_role('article', name='Breakfast plan', exact=True).get_by_role('button', name='Edit breakfast details', exact=True).click()
    expect(owner.locator('input[type=time]')).to_have_count(0)
    expect(owner.get_by_role('checkbox', name=re.compile('Vegetable poha'))).to_be_checked()
    owner.get_by_role('button', name='Save meal', exact=True).click()
    expect(owner.get_by_role('status').filter(has_text='4 portions')).to_be_visible()

    cook.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(cook.get_by_role('button', name='Cook notifications, 1 unread', exact=True)).to_be_visible()
    cook.get_by_role('button', name='Cook notifications, 1 unread', exact=True).click()
    expect(cook.locator('#requests-title')).to_have_text('Dish requests')
    expect(cook.locator('.request-card')).to_contain_text('Vegetable poha')
    capture(cook, 'cook-requests')
    cook.get_by_role('button', name='Review breakfast request', exact=True).click()
    expect(cook.get_by_role('heading', name='Requested by the household')).to_be_visible()
    cook.get_by_role('button', name='Use requested dishes').click()
    expect(cook.locator('.selected-dishes')).to_contain_text('Vegetable poha')
    cook.get_by_role('button', name='Save menu', exact=True).click()
    expect(cook.locator('.saved-menu')).to_contain_text('Vegetable poha')
    expect(cook.get_by_role('button', name='Cook notifications, 0 unread', exact=True)).to_be_visible()
    owner.reload()
    expect(owner.get_by_role('article', name='Breakfast plan', exact=True)).to_contain_text('Vegetable poha')
    for width in [1280, 390, 320]:
        owner.set_viewport_size({'width': width, 'height': 844})
        owner.get_by_role('article', name='Breakfast plan', exact=True).get_by_role('button', name='View meal', exact=True).click()
        expect(owner.get_by_role('region', name='Household dish choices')).to_be_visible()
        assert owner.evaluate('document.documentElement.scrollWidth <= innerWidth')
        owner.get_by_role('button', name='Back to daily plan', exact=True).click()


def test_sidebar_pantry_and_request_outage_keep_manual_tools_available(browser_app, pages):
    owner, cook = pages
    sign_in(cook, browser_app, 'cook', open_cook_schedule=False)
    base = f'{browser_app["url"]}/api/households/{browser_app["household_id"]}'
    assert cook.context.request.put(base + '/pantry', data={'ingredient': 'rice', 'unit': 'g', 'quantity': '500', 'state': 'confirmed'}).status == 200
    nav = cook.get_by_role('navigation', name='Kitchen screens')
    nav.get_by_role('button', name='Pantry', exact=True).click()
    expect(cook.get_by_role('heading', name='Pantry', exact=True)).to_be_visible()
    expect(cook.locator('.pantry-card')).to_contain_text('500 g')
    cook.get_by_text('Update balance', exact=True).click()
    cook.get_by_role('button', name='Save pantry check', exact=True).click()
    expect(cook.get_by_role('status').filter(has_text='shared pantry check saved')).to_be_visible()
    assert cook.context.request.get(base + '/pantry').json()[0]['quantity'] == '500'
    cook.route('**/dish-requests', lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Synthetic notification outage."}'))
    cook.get_by_role('button', name=re.compile('^Cook notifications')).click()
    expect(cook.get_by_role('button', name='Retry requests', exact=True)).to_be_visible()
    nav.get_by_role('button', name='Today', exact=True).click()
    expect(cook.get_by_role('region', name='Daily meals')).to_be_visible()
    for width in [1280, 390, 320]:
        cook.set_viewport_size({'width': width, 'height': 844})
        assert cook.evaluate('document.documentElement.scrollWidth <= innerWidth')
