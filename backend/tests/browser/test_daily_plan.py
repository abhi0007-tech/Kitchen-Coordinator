"""Three readable meals, dietary needs, away days, and explicit outage states."""
import pytest
from playwright.sync_api import expect
from test_journey import sign_in, show_day, capture, dinner

DAY = '2026-12-03'


def seed_day(app, owner, cook, scenario='normal'):
    base = f'{app["url"]}/api/households/{app["household_id"]}'
    recipes = {r['slug']: r['id'] for r in cook.context.request.get(base + '/recipes').json()}
    menus = {'breakfast': ['besan-chilla'], 'lunch': ['chana-masala'], 'dinner': ['dal-tadka', 'jeera-rice']}
    for slot in menus:
        path = f'{base}/meals/{DAY}/{slot}'
        data = {'guest_count': 8, 'is_party': True, 'dietary_tags': ['vegetarian']} if scenario == 'party' and slot == 'dinner' else {}
        response = owner.context.request.put(path, data=data)
        assert response.status == 200
        if not (scenario == 'pending' and slot == 'lunch'):
            response = owner.context.request.post(path + '/selection', data={'recipe_ids': [recipes[s] for s in menus[slot]], 'expected_version': response.json()['version']})
            assert response.status == 200, response.text()
        if scenario == 'out' and slot == 'lunch':
            meal = owner.context.request.get(path).json()
            assert owner.context.request.put(path, data={'absent_diner_ids': [d['id'] for d in meal['usual_diners']]}).status == 200
    return base


@pytest.mark.parametrize('scenario', ['normal', 'pending', 'out', 'party'])
def test_menus_pending_eating_out_and_party_for_both_roles(browser_app, pages, scenario):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner'); sign_in(cook, browser_app, 'cook')
    seed_day(browser_app, owner, cook, scenario)
    for page in pages:
        show_day(page, DAY)
        expect(page.locator('.simple-meals > article')).to_have_count(3)
        expect(page.get_by_role('article', name='Breakfast plan', exact=True)).to_contain_text('Besan chilla')
        expect(dinner(page)).to_contain_text('Dal tadka and Jeera rice')
        expect(dinner(page)).to_contain_text('7:00 PM')
        lunch = page.get_by_role('article', name='Lunch plan', exact=True)
        if scenario == 'pending':
            expect(lunch).to_contain_text('Menu pending')
            expect(lunch).to_contain_text('1:00 PM')
            expect(lunch).to_contain_text('4 people')
            expect(lunch).to_contain_text('Waiting for the household' if page == cook else 'Pick your dishes')
        elif scenario == 'out':
            expect(lunch).to_contain_text('Eating out · No cooking needed')
            expect(lunch.get_by_role('button', name='Mark as prepared')).to_have_count(0)
        else:
            expect(lunch).to_contain_text('Chana masala')
        if scenario == 'party':
            expect(dinner(page)).to_contain_text('12 people')
            expect(dinner(page)).to_contain_text('4 household members + 8 guests')
            expect(dinner(page)).to_contain_text('Vegetarian only')
        for width in [1280, 390, 320]:
            page.set_viewport_size({'width': width, 'height': 844}); page.evaluate('scrollTo(0,0)')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            box = page.get_by_role('heading', name='Besan chilla', exact=True).bounding_box()
            assert box and box['y'] + box['height'] < 844
        if scenario == 'normal':
            capture(page, 'cook-home' if page == cook else 'household-home')
    if scenario == 'party':
        dinner(cook).get_by_text('View cooking details', exact=True).click()
        expect(dinner(cook).locator('.saved-menu')).to_contain_text('600 g')
        expect(dinner(cook).locator('.saved-menu')).to_contain_text('900 g')
        expect(owner.locator('.saved-menu')).to_have_count(0)
    owner.get_by_role('button', name='Previous day', exact=True).focus(); owner.keyboard.press('Tab')
    assert owner.evaluate('getComputedStyle(document.activeElement).outlineStyle') != 'none'


def test_failed_requests_keep_manual_meal_choices_usable(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner'); sign_in(cook, browser_app, 'cook')
    seed_day(browser_app, owner, cook)
    show_day(owner, '2026-12-04')
    owner.route('**/schedule*', lambda r: r.fulfill(status=503, content_type='application/json', body='{"detail":"Synthetic outage."}'))
    owner.get_by_role('button', name='Previous day', exact=True).click()
    expect(owner.get_by_role('button', name='Retry meals', exact=True)).to_be_visible()
    expect(owner.get_by_role('heading', name='No meal needed', exact=True)).to_have_count(0)
    owner.unroute('**/schedule*'); owner.get_by_role('button', name='Retry meals', exact=True).click()
    expect(dinner(owner)).to_contain_text('Dal tadka and Jeera rice')
    owner.route('**/weekly-plan?*', lambda r: r.fulfill(status=503, content_type='application/json', body='{"detail":"Synthetic outage."}'))
    owner.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Calendar', exact=True).click()
    owner.get_by_role('button', name='Weekly meal plan', exact=True).click()
    expect(owner.get_by_role('button', name='Retry weekly plan', exact=True)).to_be_visible()
    owner.unroute('**/weekly-plan?*'); owner.get_by_role('button', name='Retry weekly plan', exact=True).click()
    expect(owner.get_by_role('heading', name='What’s cooking this week?', exact=True)).to_be_visible()
