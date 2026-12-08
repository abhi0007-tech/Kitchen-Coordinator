"""Readiness, production browser policy and serialized startup migrations."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier, Lock

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.core.config import ConfigurationError, Settings
from app.main import app


@pytest.mark.parametrize('path', ['/api/health', '/api/ready'])
@pytest.mark.parametrize('available', [True, False])
def test_readiness_is_database_only_and_redacts_failure(monkeypatch, path, available):
    import app.main as entry
    queries = []

    class Database:
        @contextmanager
        def connect(self):
            if not available:
                raise OperationalError('private-connection-details', {}, Exception('private-password'))
            yield self

        def execute(self, query):
            queries.append(str(query))
            return self

        def scalar_one(self):
            return 1

        def dispose(self):
            pass

    monkeypatch.setattr(entry, 'engine', Database())
    with TestClient(app) as client:
        response = client.get(path)
    assert response.status_code == (200 if available else 503)
    assert response.json() == ({'status': 'ok', 'database': 'connected'} if available else
                               {'status': 'unavailable', 'database': 'unavailable'})
    assert response.headers['cache-control'] == 'no-store'
    assert queries == (['SELECT 1'] if available else [])
    assert 'private' not in response.text


def test_production_cookies_and_same_origin_policy(clients, monkeypatch):
    from app.seed import DEMO_PASSWORD
    home = clients['household']
    monkeypatch.setenv('COOKIE_SECURE', 'true')
    response = home.post('/api/auth/login', json={'email': 'household@kitchen.demo', 'password': DEMO_PASSWORD})
    cookie = response.headers['set-cookie'].lower()
    assert all(value in cookie for value in ['httponly', 'secure', 'samesite=strict', 'path=/api'])
    # No wildcard/cross-origin credential policy is enabled for this one-origin app.
    preflight = home.options('/api/auth/login', headers={'Origin': 'https://unrelated.invalid',
                                                       'Access-Control-Request-Method': 'POST'})
    assert 'access-control-allow-origin' not in preflight.headers
    denied = home.post('/api/auth/logout', json={}, headers={'sec-fetch-site': 'cross-site'})
    assert denied.status_code == 403


def test_migration_configuration_is_bounded_and_backwards_compatible():
    default = Settings.from_env({})
    assert default.migrate_on_startup and default.migration_lock_timeout_seconds == 60
    assert Settings.from_env({'MIGRATE_ON_STARTUP': 'false'}).migrate_on_startup is False
    for name, value in [('MIGRATE_ON_STARTUP', 'private-value'), ('MIGRATION_LOCK_TIMEOUT_SECONDS', '0'),
                        ('MIGRATION_STATEMENT_TIMEOUT_SECONDS', '999999')]:
        with pytest.raises(ConfigurationError) as error:
            Settings.from_env({name: value})
        assert name in str(error.value) and 'private-value' not in str(error.value)


def test_starting_replicas_serialize_migrations_with_separate_timeouts(test_engine, monkeypatch):
    import app.migrate as migration
    monkeypatch.setattr(migration, 'engine', test_engine)
    real_upgrade = migration.command.upgrade
    guard = Lock()
    active, peak, calls = 0, 0, 0
    with test_engine.connect() as connection:
        before = connection.scalar(text('SHOW statement_timeout'))

    def upgrade(config, revision):
        nonlocal active, peak, calls
        with guard:
            active += 1; peak = max(peak, active); calls += 1
        try:
            connection = config.attributes['connection']
            assert connection.scalar(text('SHOW statement_timeout')) == '5min'
            assert connection.scalar(text('SHOW lock_timeout')) == '1min'
            # A real query longer than the API timeout must work during DDL.
            if calls == 1:
                connection.execute(text('SELECT pg_sleep(3.1)'))
            real_upgrade(config, revision)
        finally:
            with guard:
                active -= 1

    monkeypatch.setattr(migration.command, 'upgrade', upgrade)
    barrier = Barrier(2)
    def start(_):
        barrier.wait(timeout=15)
        migration.prepare()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(start, range(2)))
    assert peak == 1 and calls == 2
    with test_engine.connect() as connection:
        assert connection.scalar(text('SHOW statement_timeout')) == before
