"""Household breakfast choice -> cook review -> one shared saved menu."""
import re
from playwright.sync_api import expect

from test_journey import sign_in


def test_breakfast_request_defaults_and_cook_acceptance(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    breakfast = owner.get_by_role('article', name='Breakfast plan', exact=True)
    expect(breakfast).to_contain_text('8:00 AM')
    breakfast.get_by_role('button', name='Choose breakfast options', exact=True).click()
    expect(owner.get_by_role('heading', name='What would you like for breakfast?')).to_be_visible()
    owner.get_by_role('checkbox', name=re.compile('Vegetable poha')).check()
    owner.get_by_role('button', name='Send dish request to cook').click()
    expect(owner.get_by_role('status').filter(has_text='Dish request sent')).to_be_visible()
    expect(owner.locator('#plan-detail-title')).to_have_text('Menu pending')
    owner.reload()
    owner.get_by_role('article', name='Breakfast plan', exact=True).get_by_role('button', name='Edit breakfast details', exact=True).click()
    expect(owner.locator('input[type=time]')).to_have_count(0)
    expect(owner.get_by_role('checkbox', name=re.compile('Vegetable poha'))).to_be_checked()
    owner.get_by_role('button', name='Save meal', exact=True).click()
    expect(owner.get_by_role('status').filter(has_text='4 portions')).to_be_visible()

    sign_in(cook, browser_app, 'cook', open_cook_schedule=False)
    cook.get_by_role('article', name='Breakfast plan', exact=True).get_by_role('button', name='Choose dishes', exact=True).click()
    expect(cook.get_by_role('heading', name='Requested by the household')).to_be_visible()
    cook.get_by_role('button', name='Use requested dishes').click()
    expect(cook.locator('.selected-dishes')).to_contain_text('Vegetable poha')
    cook.get_by_role('button', name='Save menu', exact=True).click()
    expect(cook.locator('.saved-menu')).to_contain_text('Vegetable poha')
    owner.reload()
    expect(owner.get_by_role('article', name='Breakfast plan', exact=True)).to_contain_text('Vegetable poha')
    for width in [1280, 390, 320]:
        owner.set_viewport_size({'width': width, 'height': 844})
        owner.get_by_role('article', name='Breakfast plan', exact=True).get_by_role('button', name='View meal', exact=True).click()
        expect(owner.get_by_role('region', name='Household dish choices')).to_be_visible()
        assert owner.evaluate('document.documentElement.scrollWidth <= innerWidth')
        owner.get_by_role('button', name='Back to daily plan', exact=True).click()
