"""Guided demo through the built React app, real FastAPI and PostgreSQL.

The explicit offline DemoModel exercises the LangGraph confirmation flow.
No cloud service, provider key or mocked API response is involved.
"""
import re

from playwright.sync_api import expect

from app.ai.dependencies import get_ai_model
from app.demo.model import DemoModel
from app.main import app


def test_weekly_demo_examples_are_visible_without_creating_meal_demand(browser_app, pages):
    page, _ = pages
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    page.goto(browser_app['url'])
    page.get_by_role('button', name='Try demo', exact=True).click()
    expect(page.locator('.day-plan')).to_be_visible()
    expect(page.get_by_role('article', name='Breakfast plan', exact=True)).to_contain_text('Besan chilla')
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Weekly plan', exact=True).click()
    expect(page.get_by_role('heading', name='What’s cooking this week?')).to_be_visible()
    expect(page.get_by_role('heading', name='One dinner. Both sides of the kitchen.')).not_to_be_visible()
    expect(page.locator('.sample-meal')).not_to_have_count(0)
    expect(page.get_by_text('4 of 21 menus saved', exact=True)).to_be_visible()
    identity = page.context.request.get(browser_app['url'] + '/api/auth/me').json()
    home = identity['households'][0]
    meal_url = f'{browser_app["url"]}/api/households/{home["id"]}/meals/{home["demo"]["saturday"]}/dinner'
    assert page.context.request.get(meal_url).json()['menu'] == []
    page.get_by_role('button', name='Cook', exact=True).click()
    expect(page.get_by_role('button', name='Cook', exact=True)).to_have_attribute('aria-pressed', 'true')
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Weekly plan', exact=True).click()
    page.get_by_role('button', name='Suggest sample week', exact=True).click()
    expect(page.get_by_role('button', name='Confirm weekly menu', exact=True)).to_be_visible()
    expect(page.get_by_text('Review your week · 17 proposed menus', exact=True)).to_be_visible()
    assert page.context.request.get(meal_url).json()['menu'] == []
    page.get_by_role('button', name='Discard draft', exact=True).click()
    expect(page.get_by_text('Draft discarded. Saved meals are unchanged.', exact=True)).to_be_visible()
    expect(page.get_by_text('4 of 21 menus saved', exact=True)).to_be_visible()
    assert page.context.request.get(meal_url).json()['menu'] == []
    page.reload()
    expect(page.locator('.day-plan')).to_be_visible()
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Weekly plan', exact=True).click()
    expect(page.get_by_role('heading', name='What’s cooking this week?')).to_be_visible()
    expect(page.get_by_role('button', name='Cook', exact=True)).to_have_attribute('aria-pressed', 'true')
    expect(page.get_by_text('4 of 21 menus saved', exact=True)).to_be_visible()
    expect(page.locator('.weekly-grid .week-day')).to_have_count(7)
    for width in (320, 390, 820, 1280):
        page.set_viewport_size({'width': width, 'height': 900})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{width}px'


def saved_value(page, label, value):
    row = page.locator('.demo-results > div').filter(has=page.get_by_text(label, exact=True))
    expect(row.locator('dd')).to_have_text(value)


def guide_step(page, label):
    page.get_by_role('button', name=re.compile('^Show walkthrough')).click()
    page.get_by_role('navigation', name='Demo walkthrough steps').get_by_role('button', name=label, exact=True).click()


def test_guided_demo_confirms_scales_and_revises_without_reseeding(browser_app, pages):
    page, independent = pages
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    page.goto(browser_app['url'])
    button = page.get_by_role('button', name='Try demo', exact=True)
    bounds = button.bounding_box()
    assert bounds and bounds['x'] > 195 and bounds['y'] + bounds['height'] <= 844
    button.click()
    expect(page.locator('.day-plan')).to_be_visible()
    page.get_by_role('button', name=re.compile('^Show walkthrough')).click()
    expect(page.get_by_role('heading', name='One dinner. Both sides of the kitchen.')).to_be_visible()
    saved_value(page, 'Diners', '4')
    identity = page.context.request.get(browser_app['url'] + '/api/auth/me').json()
    home = identity['households'][0]
    saturday = home['demo']['saturday']
    assert saturday == '2026-12-05'
    base = f"{browser_app['url']}/api/households/{home['id']}"
    meal_url = f'{base}/meals/{saturday}/dinner'

    page.get_by_role('button', name='Open household request', exact=True).click()
    page.get_by_role('button', name='Use Saturday example', exact=True).click()
    page.get_by_role('button', name='Preview request', exact=True).click()
    expect(page.locator('.preview-headline')).to_contain_text('12 diners')
    assert page.context.request.get(meal_url).json()['portions'] == 4
    saved_value(page, 'Diners', '4')
    page.get_by_role('button', name='Confirm displayed changes').click()
    expect(page.locator('.meal-card[aria-pressed=true]')).to_contain_text('12')
    saved_value(page, 'Diners', '12')

    guide_step(page, 'Menu')
    page.get_by_role('button', name='Open cook’s menu', exact=True).click()
    expect(page.get_by_role('button', name='Cook', exact=True)).to_have_attribute('aria-pressed', 'true')
    for name in ['Dal tadka', 'Jeera rice']:
        page.locator('.recipe-choice').filter(has=page.get_by_text(name, exact=True)).get_by_role('button', name='Add dish').click()
    page.get_by_role('button', name='Save menu', exact=True).click()
    expect(page.locator('.saved-menu')).to_contain_text('600 g')
    expect(page.locator('.saved-menu')).to_contain_text('900 g')
    expect(page.locator('.saved-menu')).to_contain_text('5:55')
    expect(page.locator('.saved-menu')).to_contain_text('6:35')
    saved_value(page, 'Saturday rice', '900 g')
    saved_value(page, 'Shared rice to buy', '250 g')

    guide_step(page, 'Groceries')
    page.get_by_role('button', name='Open shared grocery list', exact=True).click()
    expect(page.get_by_role('heading', name='Grocery list', exact=True)).to_be_visible()
    rice = page.locator('.ingredient-card').filter(has=page.get_by_role('heading', name='Uncooked rice', exact=True))
    expect(rice.locator('.ingredient-metrics > div').last.locator('dd')).to_have_text('250 g')
    expect(rice.get_by_label('Pantry check status')).not_to_be_visible()
    rice.get_by_text('Update pantry check', exact=True).click()
    expect(rice.get_by_label('Pantry check status')).to_be_visible()
    for width in [320, 390, 820, 1280]:
        page.set_viewport_size({'width': width, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{width}px groceries'
    page.set_viewport_size({'width': 390, 'height': 844})

    guide_step(page, 'Revise')
    page.get_by_role('button', name='Edit Saturday guests', exact=True).click()
    page.get_by_label('Guests in addition to household members', exact=True).fill('6')
    page.get_by_role('button', name='Save meal', exact=True).click()
    saved_value(page, 'Diners', '10')
    saved_value(page, 'Saturday rice', '750 g')
    saved_value(page, 'Shared rice to buy', '100 g')
    guide_step(page, 'Revise')
    page.get_by_role('button', name='View revised grocery list', exact=True).click()
    expect(page.locator('.ingredient-card').filter(has=page.get_by_role('heading', name='Uncooked rice', exact=True))
           .locator('.ingredient-metrics > div').last.locator('dd')).to_have_text('100 g')
    page.reload()
    page.get_by_role('button', name=re.compile('^Show walkthrough')).click()
    saved_value(page, 'Diners', '10')
    saved_value(page, 'Shared rice to buy', '100 g')
    expect(page.get_by_role('navigation', name='Demo walkthrough steps').get_by_role('button', name='Revise', exact=True)).to_have_attribute('aria-current', 'step')
    page.get_by_role('button', name='Cook', exact=True).click()
    saved_value(page, 'Diners', '10')
    saved_value(page, 'Saturday rice', '750 g')

    independent.goto(browser_app['url'])
    independent.get_by_role('button', name='Try demo', exact=True).click()
    independent.get_by_role('button', name=re.compile('^Show walkthrough')).click()
    saved_value(independent, 'Diners', '4')
    assert independent.context.request.get(meal_url).status == 404
    assert independent.context.request.put(meal_url, data={'guest_count': 99}).status == 404
    for width in [320, 390, 820, 1280]:
        independent.set_viewport_size({'width': width, 'height': 844})
        assert independent.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{width}px guide'
    independent.set_viewport_size({'width': 390, 'height': 844})
