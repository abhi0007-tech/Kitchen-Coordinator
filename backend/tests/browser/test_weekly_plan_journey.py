"""Household weekly suggestions remain drafts until explicit confirmation."""
from playwright.sync_api import expect
from app.ai.dependencies import get_ai_model
from app.demo.model import DemoModel
from app.main import app
from test_journey import sign_in, show_day, dinner


def test_weekly_edit_confirmation_shared_refresh_and_attendance(browser_app, pages, monkeypatch):
    monkeypatch.setenv('AI_MODEL_MODE', 'demo')
    app.dependency_overrides[get_ai_model] = lambda: DemoModel()
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    owner.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Calendar', exact=True).click()
    owner.get_by_role('button', name='Weekly meal plan', exact=True).click()
    owner.get_by_label('Week of', exact=True).fill('2026-11-30')
    owner.get_by_role('button', name='Suggest sample week', exact=True).click()
    expect(owner.get_by_role('button', name='Confirm weekly menu', exact=True)).to_be_visible()
    base = f'{browser_app["url"]}/api/households/{browser_app["household_id"]}'
    assert all(not m['menu'] for m in owner.context.request.get(base + '/meals?start=2026-11-30&end=2026-12-06').json())
    owner.get_by_role('navigation', name='Choose a day').get_by_role('button', name='Monday, 30 Nov', exact=True).click()
    monday = owner.get_by_role('region', name='Monday breakfast', exact=True)
    monday.get_by_role('button', name='Edit suggestion', exact=True).click()
    monday.get_by_label('Dish 1', exact=True).select_option(label='Besan chilla')
    monday.get_by_role('button', name='Update review', exact=True).click()
    expect(monday).to_contain_text('Besan chilla')
    owner.get_by_role('button', name='Confirm weekly menu', exact=True).click()
    expect(owner.get_by_text('21 of 21 menus saved', exact=True)).to_be_visible()
    sign_in(cook, browser_app, 'cook'); show_day(cook, '2026-11-30')
    expect(cook.get_by_role('article', name='Breakfast plan', exact=True)).to_contain_text('Besan chilla')
    for width in [320, 390, 820, 1280]:
        owner.set_viewport_size({'width': width, 'height': 900})
        assert owner.evaluate('document.documentElement.scrollWidth <= innerWidth')
    owner.reload()
    owner.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Calendar', exact=True).click()
    owner.get_by_role('button', name='Weekly meal plan', exact=True).click()
    owner.get_by_label('Week of', exact=True).fill('2026-11-30')
    expect(owner.get_by_text('21 of 21 menus saved', exact=True)).to_be_visible()
