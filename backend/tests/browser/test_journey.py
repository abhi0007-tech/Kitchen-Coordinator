"""Household → cook → stock → recorded purchase → changed attendance in React."""

import re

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
    expect(page.get_by_role('heading', name=app['name'], exact=True)).to_be_visible()
    expect(page.locator('.day-plan')).to_be_visible()
    expect(page.get_by_role('region', name='Daily meals')).to_be_visible()
    if role == 'cook' and open_cook_schedule:
        open_schedule(page)


def start_here(page):
    if page.locator('.more-tools').get_attribute('open') is None:
        page.get_by_role('navigation', name='Kitchen screens').get_by_text('More kitchen tools', exact=True).click()
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Start here', exact=True).click()


def open_schedule(page):
    if page.locator('.more-tools').get_attribute('open') is None:
        page.get_by_role('navigation', name='Kitchen screens').get_by_text('More kitchen tools', exact=True).click()
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Today & Tomorrow', exact=True).click()


def open_calendar(page):
    if page.locator('.more-tools').get_attribute('open') is None:
        page.get_by_role('navigation', name='Kitchen screens').get_by_text('More kitchen tools', exact=True).click()
    page.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Meal calendar').click()
    page.get_by_label('Choose a date').fill(SATURDAY)
    expect(page.locator('.meal-cards')).to_be_visible()


def metric(card, name, quantity):
    expect(card.locator('.ingredient-metrics > div').filter(
        has=card.page.get_by_text(name, exact=True)).locator('dd')).to_have_text(f'{quantity} g')


def rice_card(page):
    return page.locator('.ingredient-card').filter(has=page.get_by_role('heading', name='Uncooked rice', exact=True))


def test_start_here_explains_roles_and_keeps_secondary_tools_reachable(browser_app, pages):
    owner, cook = pages
    owner.goto(browser_app['url'])
    expect(owner.get_by_role('heading', name='From “who’s home?” to “dinner’s ready.”')).to_be_visible()
    expect(owner.get_by_role('button', name='Try demo', exact=True)).to_be_visible()
    sign_in(owner, browser_app, 'owner')
    start_here(owner)
    expect(owner.get_by_role('list', name='How your kitchen works').get_by_role('listitem')).to_have_count(3)
    owner.get_by_role('button', name='Open meal calendar').click()
    expect(owner.get_by_label('Choose a date')).to_be_visible()
    start_here(owner)
    owner.get_by_role('button', name='Food preferences', exact=True).click()
    expect(owner.locator('.more-tools')).to_have_attribute('open', '')
    sign_in(cook, browser_app, 'cook')
    start_here(cook)
    expect(cook.get_by_role('heading', name='Your next meal, made manageable.')).to_be_visible()
    for width in [320, 390, 820, 1280]:
        cook.set_viewport_size({'width': width, 'height': 900})
        assert cook.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), f'{width}px'
    cook.get_by_role('button', name='Open cooking schedule').click()
    expect(cook.get_by_role('heading', name='Today & Tomorrow', exact=True)).to_be_visible()


def test_two_roles_purchase_retry_and_headcount_change(browser_app, pages):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    open_calendar(owner)
    expect(owner.get_by_label('Your request', exact=True)).not_to_be_visible()
    owner.get_by_text('Plan with a message', exact=True).click()
    expect(owner.get_by_label('Your request', exact=True)).to_be_visible()
    owner.get_by_text('Plan with a message', exact=True).click()
    owner.get_by_label('Guests in addition to household members', exact=True).fill('8')
    owner.get_by_label('Make this meal a party').check()
    expect(owner.locator('input[type=time]')).to_have_count(0)
    owner.get_by_label('Meal-specific dietary rule').fill('Vegetarian')
    owner.get_by_label('Vegetarian', exact=True).check()
    owner.get_by_role('button', name='Save meal', exact=True).click()
    expect(owner.get_by_role('status').filter(has_text='12 portions')).to_be_visible()

    sign_in(cook, browser_app, 'cook')
    cook.get_by_label('Preview from a specific date').fill(SATURDAY)
    dinner = cook.locator('.schedule-day').first.locator('.schedule-meal').filter(
        has=cook.get_by_role('heading', name='dinner', exact=True))
    expect(dinner).to_contain_text('12 portions')
    expect(dinner).to_contain_text('Vegetarian')
    expect(dinner).to_contain_text('7:00')
    dinner.get_by_role('button', name='Choose dishes', exact=True).click()
    cook.locator('.recipe-choice').filter(has_text='Jeera rice').get_by_role('button', name='Add dish').click()
    cook.get_by_role('button', name='Save menu', exact=True).click()
    expect(cook.locator('.saved-menu')).to_contain_text('900 g')
    cook.get_by_role('button', name='Check ingredients', exact=True).click()
    rice = rice_card(cook)
    rice.get_by_label('Pantry check status').select_option('confirmed')
    rice.get_by_label('Usable quantity', exact=True).fill('250')
    rice.get_by_role('button', name='Save pantry check').click()
    metric(rice, 'Needed', '900')
    metric(rice, 'Covered by stock', '250')
    metric(rice, 'Remaining to buy', '650')
    # Reads and repeated replacement checks never consume stock or double demand.
    cook.get_by_role('button', name='Recalculate', exact=True).click()
    metric(rice, 'Remaining to buy', '650')
    rice.get_by_role('button', name='Save pantry check').click()
    metric(rice, 'Covered by stock', '250')

    # A party purchase follows the real owner approval path.
    open_calendar(cook)
    cook.get_by_text('Party budget & owner approval', exact=True).click()
    review = cook.locator('.party-review')
    expect(review.get_by_placeholder('Price missing')).to_have_count(4)
    for field in review.get_by_placeholder('Price missing').all():
        field.fill('100')
    review.get_by_role('button', name='Save budget & estimates').click()
    expect(review.get_by_role('status')).to_be_visible()
    review.get_by_role('button', name='Submit saved plan for review').click()
    expect(review.get_by_text('submitted', exact=True)).to_be_visible()
    owner.get_by_role('button', name='Refresh plan', exact=True).click()
    owner.get_by_text('Party budget & owner approval', exact=True).click()
    owner.locator('.party-review').get_by_label('Approved party amount (INR)').fill('400')
    owner.locator('.party-review').get_by_role('button', name='Approve displayed version').click()
    expect(owner.locator('.party-review').get_by_text('approved', exact=True)).to_be_visible()

    cook.get_by_role('button', name='Check ingredients', exact=True).click()
    cook.get_by_role('button', name='Purchases & deliveries', exact=True).last.click()
    cook.get_by_label('Spending purpose').select_option(index=1)
    cook.get_by_role('checkbox', name=re.compile('Uncooked rice')).check()
    cook.get_by_label('Actual external line cost (INR)').fill('100')
    cook.get_by_label('Expected arrival (Asia/Kolkata)', exact=True).fill(f'{SATURDAY}T17:00')
    cook.get_by_role('button', name='Check limits & save proposal').click()
    expect(cook.get_by_role('status').filter(has_text='Proposal saved')).to_be_visible()
    purchases = cook.context.request.get(f"{browser_app['url']}/api/households/{browser_app['household_id']}/purchases").json()
    assert purchases[0]['blocking_reasons'] == [], purchases[0]['blocking_reasons']
    # Default spending limits are zero: explicitly approve the exact purchase too.
    owner.get_by_text('More kitchen tools', exact=True).click()
    owner.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Purchases & deliveries').click()
    owner.get_by_role('button', name='Approve this purchase amount').click()
    expect(owner.get_by_role('status').filter(has_text='Purchase spending approved')).to_be_visible()
    cook.get_by_role('button', name='Refresh purchases').click()
    with cook.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/record')) as recorded:
        cook.get_by_role('button', name='Record externally placed purchase').click()
    response = recorded.value
    assert response.status == 200
    # Replay the *same browser action*, as after a lost response, with its cookies.
    retry = cook.context.request.post(response.url, data={})
    assert retry.status == 200
    purchase_id = response.json()['id']
    expect(cook.get_by_role('heading', name=re.compile(f'^Purchase #{purchase_id} '))).to_have_count(1)

    open_calendar(owner)
    owner.get_by_label('Guests in addition to household members', exact=True).fill('6')
    owner.get_by_role('button', name='Save meal', exact=True).click()
    expect(owner.get_by_role('status').filter(has_text='10 portions')).to_be_visible()
    cook.reload()
    open_schedule(cook)
    cook.get_by_label('Preview from a specific date').fill(SATURDAY)
    dinner = cook.locator('.schedule-day').first.locator('.schedule-meal').filter(
        has=cook.get_by_role('heading', name='dinner', exact=True))
    expect(dinner).to_contain_text('10 portions')
    expect(dinner).to_contain_text('750 g')
    dinner.get_by_role('button', name='Check ingredients').click()
    metric(rice_card(cook), 'Needed', '750')
    metric(rice_card(cook), 'On-time orders', '500')
    metric(rice_card(cook), 'Remaining to buy', '0')
    cook.get_by_role('button', name='Purchases & deliveries', exact=True).last.click()
    history = cook.locator('article').filter(has=cook.get_by_role('heading', name=re.compile(f'^Purchase #{purchase_id} ')))
    expect(history).to_contain_text('650 g')
    expect(history).to_contain_text('Actual recorded cost')
    expect(cook.get_by_role('heading', name=f'uncooked rice · Purchase #{purchase_id}', exact=True)).to_have_count(1)
    # The incoming line remains 650 g; reduced future demand only allocates 500 g.
    expect(cook.locator('.delivery-line').filter(has_text='Outstanding 650')).to_have_count(1)
    overflow = cook.evaluate("""() => [...document.querySelectorAll('main *')]
        .map(node => ({tag: node.tagName, classes: node.className,
                      right: node.getBoundingClientRect().right, text: node.textContent.slice(0, 90)}))
        .filter(node => node.right > innerWidth + 1).slice(0, 12)""")
    assert cook.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), overflow


def test_open_cook_page_loses_access_after_assignment_ends(browser_app, pages, test_engine):
    owner, cook = pages
    sign_in(owner, browser_app, 'owner')
    sign_in(cook, browser_app, 'cook')
    expect(cook.get_by_role('heading', name='Today & Tomorrow', exact=True)).to_be_visible()
    with Session(test_engine) as db:
        db.execute(delete(Membership).where(Membership.household_id == browser_app['household_id'],
                                            Membership.user_id == browser_app['cook_id']))
        db.commit()
    # Polling may already have removed the button by the time the database
    # commit returns. Refocusing an old page also refreshes its memberships.
    cook.evaluate("window.dispatchEvent(new Event('focus'))")
    assert cook.context.request.get(
        f"{browser_app['url']}/api/households/{browser_app['household_id']}/schedule").status == 404
    expect(cook.get_by_role('heading', name='Choose a household', exact=True)).to_be_visible()
    expect(cook.locator('.schedule-day')).to_have_count(0)
    assert cook.context.request.put(
        f"{browser_app['url']}/api/households/{browser_app['household_id']}/pantry",
        data={'ingredient': 'rice', 'unit': 'g', 'state': 'confirmed', 'quantity': '999'}).status == 404
    owner.reload()
    expect(owner.get_by_role('heading', name=browser_app['name'], exact=True)).to_be_visible()


def test_purchase_date_controls_fit_phone_and_tablet_widths(browser_app, pages):
    owner, _ = pages
    sign_in(owner, browser_app, 'owner')
    owner.get_by_text('More kitchen tools', exact=True).click()
    owner.get_by_role('navigation', name='Kitchen screens').get_by_role('button', name='Purchases & deliveries').click()
    expect(owner.get_by_label('Shortages from')).to_be_visible()
    for width in [320, 390, 560, 820]:
        owner.set_viewport_size({'width': width, 'height': 844})
        expect(owner.get_by_label('Through', exact=True)).to_be_visible()
        assert owner.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), f'{width}px'
