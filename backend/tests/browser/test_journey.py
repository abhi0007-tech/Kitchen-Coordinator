"""The simplified household-to-cook journey through real React and FastAPI."""
from pathlib import Path
from uuid import uuid4
from playwright.sync_api import expect
from sqlalchemy import delete
from sqlalchemy.orm import Session
from app.features.households.models import Membership

SATURDAY = '2026-12-05'


def sign_in(page, app, role, open_cook_schedule=True):
    page.goto(app['url'])
    page.get_by_label('Email', exact=True).fill(app[role])
    page.get_by_label('Password', exact=True).fill(app['password'])
    page.get_by_role('button', name='Sign in', exact=True).click()
    if role == 'cook':
        page.get_by_label('Active household').select_option(str(app['household_id']))
    expect(page.locator('.simple-home')).to_be_visible()
    expect(page.get_by_role('region', name='Daily meals')).to_be_visible()


def show_day(page, day):
    nav = page.get_by_role('navigation', name='Kitchen screens')
    expect(nav).to_be_visible()
    nav.get_by_role('button', name='Home' if nav.get_by_role('button', name='Home', exact=True).count() else 'Cooking plan', exact=True).click()
    page.get_by_label('View date', exact=True).fill(day)
    expect(page.get_by_label('View date', exact=True)).to_have_value(day)
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(page.get_by_role('region', name='Daily meals')).to_be_visible()


def dinner(page):
    return page.get_by_role('article', name='Dinner plan', exact=True)


def details(card):
    if card.locator('.meal-options').get_attribute('open') is None:
        card.locator('.meal-options > summary').click()


def capture(page, name):
    directory = Path(__file__).resolve().parents[3] / '.local/mvp-review'
    directory.mkdir(parents=True, exist_ok=True)
    original = page.viewport_size
    for width in [1280, 390]:
        page.set_viewport_size({'width': width, 'height': 844})
        page.evaluate('scrollTo(0,0)')
        page.screenshot(path=str(directory / f'{name}-{width}.png'), full_page=True)
    page.set_viewport_size(original)


def test_role_navigation_hides_inventory_and_keeps_settings(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    nav = owner.get_by_role('navigation', name='Kitchen screens')
    expect(nav.get_by_role('button')).to_have_count(4)
    expect(nav).to_contain_text('Home')
    expect(nav).to_contain_text('Calendar')
    expect(nav).to_contain_text('My Cook')
    expect(nav).to_contain_text('Settings')
    expect(owner.get_by_label('View date', exact=True)).to_have_value('2026-12-03')
    nav.get_by_role('button', name='Settings', exact=True).click()
    expect(owner.get_by_role('heading', name='Food preferences', exact=True)).to_be_visible()
    sign_in(cook, browser_app, 'cook')
    nav = cook.get_by_role('navigation', name='Kitchen screens')
    expect(nav.get_by_role('button')).to_have_count(2)
    expect(nav).to_contain_text('Cooking plan')
    expect(nav).to_contain_text('Groceries')
    expect(cook.get_by_label('View date', exact=True)).to_have_value('2026-12-03')
    for page in pages:
        for label in ['Pantry', 'Meal calendar', 'Purchases & deliveries', 'More kitchen tools']:
            expect(page.get_by_role('button', name=label, exact=True)).to_have_count(0)


def test_two_roles_confirmation_retry_headcount_and_preparation(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    show_day(owner, SATURDAY)
    card = dinner(owner); details(card)
    card.get_by_label('Guests in addition to household members', exact=True).fill('8')
    card.get_by_label('Make this meal a party').check()
    card.get_by_label('Vegetarian', exact=True).check()
    card.get_by_role('button', name='Save meal details', exact=True).click()
    expect(card).to_contain_text('12 people')
    card.get_by_role('button', name='Choose dinner', exact=True).click()
    for name in ['Dal tadka', 'Jeera rice']:
        card.get_by_role('checkbox', name=name + ' Vegetarian', exact=True).check()
    with owner.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/selection')) as confirmed:
        card.get_by_role('button', name='Confirm dinner', exact=True).click()
    response = confirmed.value
    assert response.status == 200
    assert owner.context.request.post(response.url, data=response.request.post_data_json).status == 200
    expect(card).to_contain_text('Dal tadka and Jeera rice')
    sign_in(cook, browser_app, 'cook')
    show_day(cook, SATURDAY)
    expect(dinner(cook)).to_contain_text('12 people')
    dinner(cook).get_by_text('View cooking details', exact=True).click()
    expect(dinner(cook).locator('.saved-menu')).to_contain_text('600 g')
    expect(dinner(cook).locator('.saved-menu')).to_contain_text('900 g')
    details(card)
    card.get_by_label('Guests in addition to household members', exact=True).fill('6')
    card.get_by_role('button', name='Save meal details', exact=True).click()
    expect(card).to_contain_text('10 people')
    cook.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(dinner(cook)).to_contain_text('10 people')
    expect(dinner(cook).locator('.saved-menu')).to_contain_text('750 g')
    dinner(cook).get_by_role('button', name='Mark as prepared', exact=True).click()
    expect(dinner(cook).get_by_text('Prepared', exact=True)).to_be_visible()
    owner.reload(); show_day(owner, SATURDAY)
    expect(dinner(owner).get_by_text('Prepared', exact=True)).to_be_visible()


def test_open_cook_page_loses_access_after_assignment_ends(browser_app, pages, test_engine):
    _, cook = pages
    sign_in(cook, browser_app, 'cook')
    with Session(test_engine) as db:
        db.execute(delete(Membership).where(Membership.household_id == browser_app['household_id'], Membership.user_id == browser_app['cook_id']))
        db.commit()
    cook.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(cook.get_by_role('heading', name='Choose a household', exact=True)).to_be_visible()
    expect(cook.get_by_role('region', name='Daily meals')).to_have_count(0)


def test_grocery_dates_fit_phone_and_tablet_widths(browser_app, pages):
    _, cook = pages
    sign_in(cook, browser_app, 'cook')
    cook.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Groceries', exact=True).click()
    expect(cook.get_by_role('heading', name='Grocery requirements', exact=True)).to_be_visible()
    for width in [320, 390, 560, 820, 1280]:
        cook.set_viewport_size({'width': width, 'height': 844})
        assert cook.evaluate('document.documentElement.scrollWidth <= innerWidth')
        expect(cook.get_by_label('From', exact=True)).to_be_visible()
        expect(cook.get_by_label('Through', exact=True)).to_be_visible()
