"""Isolated two-role demo, real LangGraph, fake provider, real saved kitchen data."""
from playwright.sync_api import expect
import os
from app.ai.dependencies import get_ai_model
from app.demo.model import DemoModel
from app.main import app
from test_journey import dinner, details, capture


def pace(page, seconds):
    # Recording is explicitly opt-in; normal CI has no presentation delays.
    if os.environ.get('KC_RECORD_DEMO') == 'true':
        page.wait_for_timeout(seconds * 1000)


def enter(page, app):
    page.goto(app['url']); page.get_by_role('button', name='Try demo', exact=True).click()
    expect(page.locator('.simple-home')).to_be_visible()
    return page.context.request.get(app['url'] + '/api/auth/me').json()['households'][0]


def test_weekly_demo_drafts_can_be_discarded_without_creating_demand(browser_app, pages):
    page, _ = pages
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    home = enter(page, browser_app)
    base = f'{browser_app["url"]}/api/households/{home["id"]}'
    meal = f'{base}/meals/{home["demo"]["saturday"]}/dinner'
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Calendar', exact=True).click()
    page.get_by_role('button', name='Weekly meal plan', exact=True).click()
    expect(page.locator('.sample-meal')).to_have_count(0)
    page.get_by_role('button', name='Suggest sample week', exact=True).click()
    expect(page.get_by_role('button', name='Confirm weekly menu', exact=True)).to_be_visible()
    assert page.context.request.get(meal).json()['menu'] == []
    page.get_by_role('button', name='Discard draft', exact=True).click()
    expect(page.get_by_text('Draft discarded. Saved meals are unchanged.', exact=True)).to_be_visible()
    assert page.context.request.get(meal).json()['menu'] == []


def test_everyday_guest_request_reaches_review_after_focused_questions(browser_app, pages):
    page, _ = pages
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    enter(page, browser_app)
    page.get_by_label('Your request', exact=True).fill('Tomorrow 4 more Guests , And 2 vegetarian and 2 non vegetarian')
    page.get_by_role('button', name='Review request', exact=True).click()
    panel = page.locator('.assistant-panel')
    expect(panel.get_by_role('status')).to_contain_text('Which meal on 2026-12-04')
    page.get_by_label('Your answer', exact=True).fill('dinner')
    page.get_by_role('button', name='Answer & review', exact=True).click()
    expect(panel.get_by_role('status')).to_contain_text('Separate vegetarian and non-vegetarian portions')
    page.get_by_label('Your answer', exact=True).fill('guests only')
    page.get_by_role('button', name='Answer & review', exact=True).click()
    # Friday's seeded two absences remain: two household diners + four guests.
    expect(panel.locator('.preview-headline')).to_contain_text('6 diners')
    expect(panel.get_by_role('button', name='Confirm displayed changes', exact=True)).to_be_visible()


def test_guided_demo_confirms_scales_revises_and_preserves_isolation(browser_app, pages):
    page, independent = pages
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    home = enter(page, browser_app)
    pace(page, 8)
    base = f'{browser_app["url"]}/api/households/{home["id"]}'
    meal_url = f'{base}/meals/{home["demo"]["saturday"]}/dinner'
    page.get_by_role('button', name='Open Saturday', exact=True).click()
    page.get_by_role('button', name='Use Saturday example', exact=True).click()
    pace(page, 10)
    page.get_by_role('button', name='Review request', exact=True).click()
    expect(page.locator('.preview-headline')).to_contain_text('12 diners')
    assert page.context.request.get(meal_url).json()['portions'] == 4
    assert page.context.request.get(meal_url).json()['menu'] == []
    pace(page, 16)
    page.get_by_role('button', name='Confirm displayed changes', exact=True).click()
    expect(dinner(page)).to_contain_text('12 people')
    expect(dinner(page)).to_contain_text('Dal tadka and Jeera rice')
    pace(page, 10)
    capture(page, 'demo-household')
    page.get_by_role('button', name='Cook', exact=True).click()
    expect(dinner(page)).to_contain_text('12 people')
    dinner(page).get_by_text('View cooking details', exact=True).click()
    expect(dinner(page).locator('.saved-menu')).to_contain_text('600 g')
    expect(dinner(page).locator('.saved-menu')).to_contain_text('900 g')
    expect(dinner(page).locator('.saved-menu')).to_contain_text('5:55')
    pace(page, 16)
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Groceries', exact=True).click()
    rice = page.locator('.ingredient-card').filter(has=page.get_by_role('heading', name='Uncooked rice', exact=True))
    expect(rice.locator('.grocery-buy')).to_have_text('250 g to buy')
    rice.scroll_into_view_if_needed()
    pace(page, 14)
    page.get_by_role('button', name='Household', exact=True).click()
    page.get_by_role('button', name='Open Saturday', exact=True).click()
    details(dinner(page))
    dinner(page).get_by_label('Guests in addition to household members', exact=True).fill('6')
    pace(page, 8)
    dinner(page).get_by_role('button', name='Save meal details', exact=True).click()
    expect(dinner(page)).to_contain_text('10 people')
    pace(page, 8)
    page.get_by_role('button', name='Cook', exact=True).click()
    expect(dinner(page)).to_contain_text('10 people')
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Groceries', exact=True).click()
    expect(rice.locator('.grocery-buy')).to_have_text('100 g to buy')
    rice.scroll_into_view_if_needed()
    pace(page, 14)
    capture(page, 'demo-groceries')
    page.reload()
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Groceries', exact=True).click()
    expect(rice.locator('.grocery-buy')).to_have_text('100 g to buy')
    enter(independent, browser_app)
    assert independent.context.request.get(meal_url).status == 404
    assert independent.context.request.put(meal_url, data={'guest_count': 99}).status == 404
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Cooking plan', exact=True).click()
    page.get_by_role('button', name='Open Saturday', exact=True).click()
    dinner(page).get_by_role('button', name='Mark as prepared', exact=True).click()
    expect(dinner(page).get_by_text('Prepared', exact=True)).to_be_visible()
    pace(page, 8)


def test_clarification_discard_and_provider_failure_leave_manual_choices_usable(browser_app, pages, monkeypatch):
    page, _ = pages
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    home = enter(page, browser_app)
    page.get_by_role('button', name='Open Saturday', exact=True).click()
    page.get_by_role('button', name='Try a clarification', exact=True).click()
    page.get_by_role('button', name='Review request', exact=True).click()
    expect(page.get_by_label('Your answer', exact=True)).to_be_visible()
    page.get_by_label('Your answer', exact=True).fill('eight total')
    page.get_by_role('button', name='Answer & review', exact=True).click()
    expect(page.locator('.preview-headline')).to_contain_text('8 diners')
    page.get_by_role('button', name='Discard draft', exact=True).click()
    base = f'{browser_app["url"]}/api/households/{home["id"]}/meals/{home["demo"]["saturday"]}/dinner'
    assert page.context.request.get(base).json()['portions'] == 4
    class FailedModel:
        mode = 'demo'
        def complete(self, *args):
            raise RuntimeError('Synthetic provider failure')
    app.dependency_overrides[get_ai_model] = lambda: FailedModel()
    page.get_by_role('button', name='New request', exact=True).click()
    page.get_by_label('Your request', exact=True).fill('Suggest vegetarian dinner.')
    page.get_by_role('button', name='Review request', exact=True).click()
    expect(page.locator('.assistant-panel').get_by_role('alert')).to_be_visible()
    assert page.context.request.get(base).json()['menu'] == []
    dinner(page).get_by_role('button', name='Choose dinner', exact=True).click()
    dinner(page).get_by_role('checkbox', name='Dal tadka Vegetarian', exact=True).check()
    dinner(page).get_by_role('button', name='Confirm dinner', exact=True).click()
    expect(dinner(page)).to_contain_text('Dal tadka')
