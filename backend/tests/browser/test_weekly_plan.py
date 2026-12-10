"""Weekly menus through the production React and FastAPI entry points."""
from playwright.sync_api import expect

from app.ai.dependencies import get_ai_model
from app.demo.model import weekly_example
from app.main import app
from test_journey import sign_in, open_calendar


class WeeklyModel:
    mode = 'demo'

    def complete(self, schema, instructions, payload):
        menus = weekly_example(payload)
        catalog = {r['slug']: r['id'] for r in payload['catalog']}
        for menu in menus:
            if menu['date'] == '2026-12-05' and menu['slot'] == 'dinner':
                menu['recipe_ids'] = [catalog['dal-tadka'], catalog['jeera-rice']]
        return schema(menus=menus)


def show_week(page):
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Weekly plan', exact=True).click()
    page.get_by_label('Week of', exact=True).fill('2026-11-30')
    page.get_by_role('navigation', name='Choose a day').get_by_role('button', name='Saturday, 5 Dec', exact=True).click()
    expect(page.get_by_role('article', name='Saturday, 5 Dec')).to_be_visible()


def test_weekly_draft_edit_confirm_shared_refresh_and_attendance(browser_app, pages, monkeypatch):
    monkeypatch.setenv('AI_MODEL_MODE', 'demo')
    app.dependency_overrides[get_ai_model] = lambda: WeeklyModel()
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    open_calendar(owner)
    owner.get_by_label('Guests in addition to household members', exact=True).fill('8')
    owner.get_by_label('Make this meal a party').check()
    owner.get_by_label('Serving time (required for a party)').fill('19:00')
    owner.get_by_label('Meal-specific dietary rule').fill('Vegetarian')
    owner.get_by_role('button', name='Save meal', exact=True).click()
    expect(owner.locator('.meal-card[aria-pressed=true]')).to_contain_text('12')
    show_week(owner)
    expect(owner.get_by_role('region', name='Saturday dinner', exact=True)).to_contain_text('12 diners')
    sign_in(cook, browser_app, 'cook')
    show_week(cook)
    cook.get_by_role('button', name='Suggest sample week', exact=True).click()
    expect(cook.get_by_role('button', name='Confirm weekly menu', exact=True)).to_be_visible()
    meal_url = f'{browser_app["url"]}/api/households/{browser_app["household_id"]}/meals/2026-12-05/dinner'
    assert owner.context.request.get(meal_url).json()['menu'] == []
    saturday = cook.get_by_role('region', name='Saturday dinner', exact=True)
    expect(saturday).to_contain_text('Dal tadka + Jeera rice')
    cook.get_by_role('navigation', name='Choose a day').get_by_role('button', name='Monday, 30 Nov', exact=True).click()
    monday = cook.get_by_role('region', name='Monday breakfast', exact=True)
    monday.get_by_role('button', name='Edit suggestion').click()
    monday.get_by_label('Dish 1', exact=True).select_option(label='Besan chilla')
    monday.get_by_role('button', name='Update preview').click()
    expect(monday).to_contain_text('Besan chilla')
    cook.get_by_role('button', name='Confirm weekly menu', exact=True).click()
    expect(cook.get_by_text('21 of 21 menus saved', exact=True)).to_be_visible()
    owner.reload()
    show_week(owner)
    saved = owner.get_by_role('region', name='Saturday dinner', exact=True)
    expect(saved).to_contain_text('Dal tadka + Jeera rice')
    saved.get_by_role('button', name='View meal', exact=True).click()
    expect(owner.locator('.saved-menu')).to_contain_text('600 g')
    expect(owner.locator('.saved-menu')).to_contain_text('900 g')
    owner.get_by_role('button', name='Edit dinner details', exact=True).click()
    owner.get_by_label('Guests in addition to household members', exact=True).fill('6')
    owner.get_by_role('button', name='Save meal', exact=True).click()
    expect(owner.get_by_role('status').filter(has_text='10 portions')).to_be_visible()
    cook.reload()
    show_week(cook)
    expect(cook.get_by_role('region', name='Saturday dinner', exact=True)).to_contain_text('10 diners')
    meal = cook.context.request.get(meal_url).json()
    assert meal['menu'][0]['ingredients'][0]['quantity'] == '500'
    assert meal['menu'][1]['ingredients'][0]['quantity'] == '750'
    for width in (320, 390, 820, 1280):
        cook.set_viewport_size({'width': width, 'height': 900})
        assert cook.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{width}px'
