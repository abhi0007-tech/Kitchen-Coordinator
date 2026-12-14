"""Real HTTP + built React, with synthetic identities in disposable PostgreSQL.

No test-only routes or mocked API responses. Each browser context has its own
cookie jar. Only loopback traffic is allowed, including from the browser.
"""

from datetime import datetime, timezone
import os
import socket
from threading import Thread
from time import monotonic, sleep
from uuid import uuid4
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright
from sqlalchemy.orm import Session
import uvicorn

from app.ai.dependencies import get_ai_model
from app.core.auth import password_hash
from app.core.clock import current_time
from app.db.session import get_db
from app.features.households.models import Diner, Household, Membership, User
from app.main import app, frontend_dist


NOW = datetime(2026, 12, 3, 6, tzinfo=timezone.utc)
PASSWORD = 'synthetic-browser-password'


class BrowserDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)


class NoProvider:
    mode = 'demo'

    def complete(self, *args, **kwargs):
        raise AssertionError('This manual browser journey must not call a provider')


@pytest.fixture
def browser_app(test_engine, monkeypatch):
    assert (frontend_dist / 'index.html').is_file(), 'Run npm.cmd run build in frontend/ first'
    monkeypatch.setenv('COOKIE_SECURE', 'false')
    # Demo logins expire on the scenario clock. Keep authentication on that
    # clock too, so a fixed demo date does not become an expired session later.
    monkeypatch.setattr('app.core.auth.datetime', BrowserDateTime)
    suffix = uuid4().hex
    with Session(test_engine) as db:
        home = Household(name=f'Browser kitchen {suffix[:8]}', timezone='Asia/Kolkata')
        encoded = password_hash(PASSWORD)
        owner = User(name='Test Owner', email=f'owner-{suffix}@example.invalid', password_hash=encoded)
        cook = User(name='Test Cook', email=f'cook-{suffix}@example.invalid', password_hash=encoded)
        db.add_all([home, owner, cook]); db.flush()
        db.add_all([Membership(household_id=home.id, user_id=owner.id, role='household'),
                    Membership(household_id=home.id, user_id=cook.id, role='cook')])
        db.add_all([Diner(household_id=home.id, name=name, meal_slots=['breakfast', 'lunch', 'dinner'])
                    for name in ['Test Owner', 'Test Rahul', 'Test Meera', 'Test Arjun']])
        identities = dict(household_id=home.id, name=home.name, owner=owner.email, cook=cook.email,
                          cook_id=cook.id, password=PASSWORD)
        db.commit()

    def database():
        with Session(test_engine) as db:
            yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides.update({get_db: database, current_time: lambda: NOW,
                                     get_ai_model: lambda: NoProvider()})
    # Hand Uvicorn an already bound socket: no free-port race.
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    url = f'http://127.0.0.1:{sock.getsockname()[1]}'
    # Bound idle sockets and shutdown on Windows too; keep the stopped-thread
    # assertion below so one browser scenario cannot leak into the next.
    server = uvicorn.Server(uvicorn.Config(app, log_level='warning', access_log=False,
        timeout_keep_alive=1, timeout_graceful_shutdown=5))
    thread = Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
    thread.start()
    try:
        deadline = monotonic() + 15
        while not server.started and thread.is_alive() and monotonic() < deadline:
            sleep(.05)
        assert server.started, 'FastAPI browser test server did not start'
        yield identities | {'url': url}
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        sock.close()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        assert not thread.is_alive(), 'Browser test server failed to stop'


@pytest.fixture
def browser():
    with sync_playwright() as playwright:
        expect.set_options(timeout=15000)
        options = {'headless': True}
        if os.environ.get('KC_BROWSER_CHANNEL'):
            options['channel'] = os.environ['KC_BROWSER_CHANNEL']
        browser = playwright.chromium.launch(**options)
        yield browser
        browser.close()


@pytest.fixture
def pages(browser, browser_app, request):
    recording = os.environ.get('KC_RECORD_DEMO') == 'true' and request.node.name == 'test_guided_demo_confirms_scales_revises_and_preserves_isolation'
    directory = Path(__file__).resolve().parents[3] / '.local/mvp-review'
    contexts = []
    for index in range(2):
        options = {'viewport': {'width': 1280, 'height': 900} if recording and index == 0 else {'width': 390, 'height': 844},
                   'locale': 'en-IN', 'timezone_id': 'Asia/Kolkata'}
        if recording and index == 0:
            directory.mkdir(parents=True, exist_ok=True)
            options.update(record_video_dir=str(directory / 'raw-video'), record_video_size={'width': 1280, 'height': 900})
        contexts.append(browser.new_context(**options))
    errors, external = [], []
    from urllib.parse import urlsplit

    def offline(route):
        if urlsplit(route.request.url).netloc == urlsplit(browser_app['url']).netloc:
            route.continue_()
        else:
            external.append(route.request.url)
            route.abort()

    result = []
    for context in contexts:
        context.route('**/*', offline)
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_default_timeout(15000)
        result.append(page)
    try:
        yield result
        assert errors == [], f'Browser JavaScript errors: {errors}'
        assert external == [], 'The browser attempted non-local traffic'
    finally:
        video = result[0].video if recording and result else None
        for context in contexts:
            context.close()
        if video:
            video.save_as(str(directory / 'kitchen-coordinator-walkthrough.webm'))
