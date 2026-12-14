"""Submission profile through the existing demo entry and two-role screens."""
from playwright.sync_api import expect


def test_three_member_submission_demo_refresh_and_roles(browser_app, pages):
    page, other = pages
    page.set_viewport_size({'width': 390, 'height': 844})
    page.goto(browser_app['url'] + '/?demo=submission')
    expect(page.locator('.demo-entry-description')).to_contain_text('three-person')
    page.get_by_role('button', name='Try demo', exact=True).click()
    expect(page.locator('.simple-home')).to_be_visible()
    expect(page.get_by_role('article', name='Dinner plan', exact=True)).to_contain_text('2 people')
    expect(page.get_by_role('article', name='Lunch plan', exact=True)).to_contain_text('Menu pending')
    user = page.context.request.get(browser_app['url'] + '/api/auth/me').json()
    home = user['households'][0]
    assert home['demo']['member_count'] == 3
    page.get_by_role('button', name='Review groceries', exact=True).click()
    expect(page.locator('.approval-card')).to_have_count(1)
    expect(page.locator('.approval-card')).to_contain_text('dry dal')
    page.reload()
    page.get_by_role('button', name='Cook', exact=True).click()
    expect(page.get_by_role('article', name='Dinner plan', exact=True)).to_contain_text('2 people')
    page.get_by_role('button', name='Open Saturday', exact=True).click()
    card = page.get_by_role('article', name='Dinner plan', exact=True)
    expect(card).to_contain_text('6 people')
    expect(card).to_contain_text("Meera's birthday")
    expect(card).to_contain_text('Dal tadka and Jeera rice')
    for width in [320, 390, 1280]:
        page.set_viewport_size({'width': width, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    other.goto(browser_app['url'] + '/?demo=submission')
    other.get_by_role('button', name='Try demo', exact=True).click()
    expect(other.locator('.simple-home')).to_be_visible()
    assert other.context.request.get(browser_app['url'] + f'/api/households/{home["id"]}/purchases').status == 404
