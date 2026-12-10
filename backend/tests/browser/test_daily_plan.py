"""Readable first-screen meals using real sessions, calendar APIs and recipes."""
import re

import pytest
from playwright.sync_api import expect

from test_journey import sign_in

DAY = '2026-12-03'


def seed_day(app, owner, cook, scenario='normal'):
    base = f'{app["url"]}/api/households/{app["household_id"]}'
    recipes = {r['slug']: r['id'] for r in cook.context.request.get(base + '/recipes').json()}
    menus = {'breakfast': ['besan-chilla'], 'lunch': ['chana-masala'], 'dinner': ['dal-tadka', 'jeera-rice']}
    for slot, clock in [('breakfast', '08:00'), ('lunch', '13:00'), ('dinner', '19:00')]:
        path = f'{base}/meals/{DAY}/{slot}'
        data = {'serving_time': clock}
        if scenario == 'party' and slot == 'dinner':
            data.update(guest_count=8, is_party=True, dietary_rule='Vegetarian', dietary_tags=['vegetarian'])
        response = owner.context.request.put(path, data=data)
        assert response.status == 200, response.text()
        ids = [] if scenario == 'pending' and slot == 'lunch' else [recipes[slug] for slug in menus[slot]]
        response = cook.context.request.put(path + '/menu', data={'recipe_ids': ids})
        assert response.status == 200, response.text()
    return base


def assert_first_screen(page, scenario, cook=False):
    expect(page.locator('#day-plan-title')).to_have_text('Thursday, 3 December')
    expect(page.locator('.day-meals > article')).to_have_count(3)
    for slot in ['Breakfast', 'Lunch', 'Dinner']:
        expect(page.get_by_role('article', name=f'{slot} plan', exact=True)).to_be_visible()
    breakfast = page.get_by_role('article', name='Breakfast plan', exact=True)
    dinner = page.get_by_role('article', name='Dinner plan', exact=True)
    expect(breakfast.get_by_role('heading', name='Besan chilla', exact=True)).to_be_visible()
    expect(dinner.get_by_role('heading', name='Dal tadka and Jeera rice', exact=True)).to_be_visible()
    expect(dinner).to_contain_text('7:00 PM')
    expect(dinner).to_contain_text('12 people' if scenario == 'party' else '4 people')
    lunch = page.get_by_role('article', name='Lunch plan', exact=True)
    if scenario == 'pending':
        expect(lunch.get_by_role('heading', name='Menu pending')).to_be_visible()
        expect(lunch).to_contain_text('1:00 PM')
        expect(lunch).to_contain_text('4 people')
        expect(lunch.get_by_role('button', name='Choose dishes' if cook else 'Edit lunch details', exact=True)).to_be_visible()
        if not cook:
            expect(lunch).to_contain_text('Your cook hasn’t chosen the dishes yet.')
    elif scenario == 'out':
        expect(lunch).to_contain_text('Eating out · No cooking needed')
        expect(lunch.get_by_role('button', name='Choose dishes')).to_have_count(0)
    else:
        expect(lunch.get_by_role('heading', name='Chana masala')).to_be_visible()
    if scenario == 'party':
        expect(dinner).to_contain_text('4 household members + 8 guests')
        expect(dinner).to_contain_text('Vegetarian only')
        expect(dinner).to_contain_text('Household dinner party')
    for width in [1280, 390, 320]:
        page.set_viewport_size({'width': width, 'height': 844})
        page.evaluate('scrollTo(0, 0)')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{scenario}: {width}px'
        box = breakfast.get_by_role('heading', name='Besan chilla', exact=True).bounding_box()
        assert box and box['y'] + box['height'] < 844, 'Actual dish information must be in the first phone viewport'
    page.set_viewport_size({'width': 390, 'height': 844})


@pytest.mark.parametrize('scenario', ['normal', 'pending', 'out', 'party'])
def test_today_menus_pending_eating_out_and_party_for_both_roles(browser_app, pages, scenario):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    sign_in(cook, browser_app, 'cook', open_cook_schedule=False)
    base = seed_day(browser_app, owner, cook, scenario)
    if scenario == 'out':
        owner.reload()
        owner.get_by_role('article', name='Lunch plan', exact=True).get_by_role('button', name='Edit lunch details', exact=True).click()
        owner.get_by_role('button', name='Mark household as eating out', exact=True).click()
        owner.get_by_role('button', name='Save meal', exact=True).click()
        expect(owner.get_by_role('status').filter(has_text='0 portions')).to_be_visible()
    for page in pages:
        page.reload()
        expect(page.get_by_role('region', name='Daily meals')).to_be_visible()
        assert_first_screen(page, scenario, cook=page == cook)

    if scenario == 'normal':
        owner.locator('.day-controls').get_by_role('button', name='Previous day', exact=False).focus()
        owner.keyboard.press('Tab')
        assert owner.evaluate('getComputedStyle(document.activeElement).outlineStyle') != 'none'
        owner.get_by_role('button', name='Next day', exact=False).click()
        expect(owner.locator('#day-plan-title')).to_have_text('Friday, 4 December')
        owner.get_by_role('button', name='Previous day', exact=False).click()
        expect(owner.locator('#day-plan-title')).to_have_text('Thursday, 3 December')
        owner.get_by_role('article', name='Dinner plan', exact=True).get_by_role('button', name='View meal', exact=True).click()
        expect(owner.locator('#plan-detail-title')).to_have_text('Dal tadka and Jeera rice')
        expect(owner.get_by_role('button', name='Change dishes', exact=True)).to_have_count(0)
        owner.get_by_role('button', name='Back to daily plan', exact=True).click()
        expect(owner.locator('#day-plan-title')).to_have_text('Thursday, 3 December')
        owner.get_by_role('button', name='View full week', exact=True).click()
        expect(owner.locator('.weekly-grid .week-day:visible')).to_have_count(1)
        expect(owner.get_by_role('article', name='Thursday, 3 Dec', exact=True)).to_contain_text('Dal tadka + Jeera rice')
        owner.get_by_role('region', name='Thursday dinner', exact=True).get_by_role('button', name='View meal', exact=True).click()
        expect(owner.locator('#plan-detail-title')).to_have_text('Dal tadka and Jeera rice')
        owner.get_by_role('button', name='Back to weekly plan', exact=True).click()
        expect(owner.get_by_role('navigation', name='Choose a day').get_by_role('button', name='Thursday, 3 Dec', exact=True)).to_have_attribute('aria-pressed', 'true')
        expect(owner.locator('.weekly-grid .week-day:visible')).to_have_count(1)
    elif scenario == 'pending':
        cook.get_by_role('article', name='Lunch plan', exact=True).get_by_role('button', name='Choose dishes', exact=True).click()
        expect(cook.get_by_role('heading', name='Lunch details', exact=True)).to_be_visible()
        expect(cook.get_by_text('Choose dishes in cooking order', exact=True)).to_be_visible()
        cook.get_by_role('button', name='Back to meal', exact=True).click()
        expect(cook.locator('#plan-detail-title')).to_have_text('Menu pending')
    elif scenario == 'out':
        cook.get_by_role('article', name='Lunch plan', exact=True).get_by_role('button', name='View meal', exact=True).click()
        expect(cook.get_by_text('Eating out · No cooking needed', exact=True)).to_be_visible()
        expect(cook.get_by_role('region', name='Cooking plan', exact=True)).to_have_count(0)
    else:
        ingredient_pattern = '**/meals/*/dinner/ingredients?*'
        cook.route(ingredient_pattern, lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Synthetic outage."}'))
        cook.get_by_role('article', name='Dinner plan', exact=True).get_by_role('button', name='View cooking plan', exact=True).click()
        expect(cook.locator('.saved-menu')).to_contain_text('600 g')
        expect(cook.locator('.saved-menu')).to_contain_text('900 g')
        expect(cook.locator('.saved-menu')).to_contain_text('5:55')
        expect(cook.get_by_role('heading', name='Ingredients to check or buy', exact=True)).to_be_visible()
        expect(cook.get_by_role('button', name='Retry ingredient check', exact=True)).to_be_visible()
        cook.unroute(ingredient_pattern)
        cook.get_by_role('button', name='Retry ingredient check', exact=True).click()
        expect(cook.locator('.meal-shortages')).to_contain_text('uncooked rice')
        expect(cook.locator('.meal-shortages')).to_contain_text('Needs checking')
        cook.get_by_role('button', name='Change dishes', exact=True).click()
        cook.get_by_role('button', name='Change dishes', exact=True).click()
        cook.locator('.recipe-choice').filter(has=cook.get_by_text('Chicken curry', exact=True)).get_by_role('button', name='Add dish').click()
        cook.get_by_role('button', name='Save menu', exact=True).click()
        conflict = cook.locator('.selected-dishes li').filter(has=cook.get_by_text('Chicken curry', exact=True))
        expect(conflict.locator('.selection-conflict')).to_contain_text('Vegetarian')
        assert [r['slug'] for r in cook.context.request.get(f'{base}/meals/{DAY}/dinner').json()['menu']] == ['dal-tadka', 'jeera-rice']


def test_failed_requests_keep_meals_and_manual_navigation_usable(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    sign_in(cook, browser_app, 'cook', open_cook_schedule=False)
    seed_day(browser_app, owner, cook)
    owner.reload()
    expect(owner.get_by_role('heading', name='Dal tadka and Jeera rice', exact=True)).to_be_visible()
    pattern = '**/api/households/*/schedule*'
    owner.route(pattern, lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Synthetic outage."}'))
    owner.locator('.day-controls').get_by_role('button', name='Today', exact=True).click()
    expect(owner.get_by_role('button', name='Retry meals', exact=True)).to_be_visible()
    expect(owner.get_by_role('heading', name='No meal needed', exact=True)).to_have_count(0)
    owner.unroute(pattern)
    owner.get_by_role('button', name='Retry meals', exact=True).click()
    expect(owner.get_by_role('heading', name='Dal tadka and Jeera rice', exact=True)).to_be_visible()
    owner.route('**/weekly-plan?*', lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Synthetic outage."}'))
    owner.get_by_role('button', name='View full week', exact=True).click()
    expect(owner.get_by_role('button', name='Retry weekly plan', exact=True)).to_be_visible()
    owner.unroute('**/weekly-plan?*')
    owner.get_by_role('button', name='Retry weekly plan', exact=True).click()
    expect(owner.get_by_role('article', name='Thursday, 3 Dec', exact=True)).to_be_visible()
    owner.get_by_role('region', name='Thursday dinner', exact=True).get_by_role('button', name='View meal', exact=True).click()
    expect(owner.locator('#plan-detail-title')).to_have_text('Dal tadka and Jeera rice')
    expect(owner.locator('.saved-menu')).to_contain_text('300 g')
