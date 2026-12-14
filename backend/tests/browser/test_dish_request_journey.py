"""Breakfast is confirmed by the household, then appears in the cook's plan."""
import re
from playwright.sync_api import expect
from test_journey import sign_in, show_day


def test_breakfast_choice_notifies_cook_and_persists(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner'); sign_in(cook, browser_app, 'cook')
    show_day(owner, '2026-12-04'); show_day(cook, '2026-12-04')
    breakfast = owner.get_by_role('article', name='Breakfast plan', exact=True)
    breakfast.get_by_role('button', name='Choose breakfast', exact=True).click()
    breakfast.get_by_label('Find a dish', exact=True).fill('poha')
    breakfast.get_by_role('checkbox', name='Vegetable poha Vegetarian', exact=True).check()
    breakfast.get_by_role('button', name='Confirm breakfast', exact=True).click()
    expect(breakfast).to_contain_text('Vegetable poha')
    cook.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(cook.get_by_role('article', name='Breakfast plan', exact=True)).to_contain_text('Vegetable poha')
    expect(cook.get_by_role('button', name='Cook notifications, 1 unread', exact=True)).to_be_visible()
    cook.get_by_role('button', name='Cook notifications, 1 unread', exact=True).click()
    cook.get_by_role('button', name='Review breakfast request', exact=True).click()
    expect(cook.get_by_role('button', name='Cook notifications, 0 unread', exact=True)).to_be_visible()
    owner.reload(); show_day(owner, '2026-12-04')
    expect(owner.get_by_role('article', name='Breakfast plan', exact=True)).to_contain_text('Vegetable poha')


def test_notification_outage_does_not_expose_inventory_or_block_cooking_plan(browser_app, pages):
    _, cook = pages
    sign_in(cook, browser_app, 'cook')
    cook.route('**/dish-requests', lambda r: r.fulfill(status=503, content_type='application/json', body='{"detail":"Synthetic outage."}'))
    cook.get_by_role('button', name=re.compile('^Cook notifications')).click()
    expect(cook.get_by_role('button', name='Retry requests', exact=True)).to_be_visible()
    cook.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Home', exact=True).click()
    expect(cook.get_by_role('region', name='Daily meals')).to_be_visible()
    cook.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Groceries', exact=True).click()
    expect(cook.get_by_role('heading', name='Grocery requirements', exact=True)).to_be_visible()
    expect(cook.get_by_label('Pantry check status')).to_have_count(0)
    expect(cook.get_by_role('button', name='Purchases & deliveries', exact=True)).to_have_count(0)
