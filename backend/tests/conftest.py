"""Real PostgreSQL integration tests in a disposable, uniquely named schema.

Never create/drop application tables in public or modify the local demo data.
Each test uses an outer transaction; endpoint commits release only savepoints.
"""

from pathlib import Path
from uuid import uuid4

import pytest
import httpx
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.session import engine, get_db
from app.main import app
from app.seed import DEMO_PASSWORD, seed_demo


def pytest_addoption(parser):
    parser.addoption('--live-model-evals', action='store_true', default=False,
                     help='Allow marked quality examples to call the paid model provider.')


def pytest_collection_modifyitems(config, items):
    if not config.getoption('--live-model-evals'):
        disabled = pytest.mark.skip(reason='Paid model evaluation requires --live-model-evals')
        for item in items:
            if item.get_closest_marker('live_model'):
                item.add_marker(disabled)


def live_evaluation(request):
    return bool(request.node.get_closest_marker('live_model') and request.config.getoption('--live-model-evals'))


@pytest.fixture(autouse=True)
def no_paid_provider_key(request, monkeypatch):
    if live_evaluation(request):
        return
    # Provider adapter tests supply a dummy key and fake HTTP client explicitly.
    # Empty values also prevent dotenv from reloading a developer's real key.
    monkeypatch.setenv('LLM_API_KEY', '')
    monkeypatch.setenv('OPENAI_API_KEY', '')
    monkeypatch.setenv('LLM_REQUIRED', 'false')
    # Local development may enable the live provider for demo sessions.
    # Pin test modes so no user's private provider settings affect this suite.
    monkeypatch.setenv('AI_MODEL_MODE', 'provider')
    monkeypatch.setenv('DEMO_AI_MODE', 'demo')


@pytest.fixture(autouse=True)
def offline_http(request, monkeypatch):
    if live_evaluation(request):
        return
    # MockTransport and TestClient remain usable. Accidentally constructing a
    # real provider client must fail before DNS, network traffic or paid work.
    original = httpx.HTTPTransport.handle_request
    async_original = httpx.AsyncHTTPTransport.handle_async_request

    def check(request):
        if request.url.host not in {'localhost', '127.0.0.1', '::1'}:
            raise AssertionError('External HTTP is disabled in offline tests; inject a fake provider.')

    def send(self, request):
        check(request)
        return original(self, request)

    async def async_send(self, request):
        check(request)
        return await async_original(self, request)

    monkeypatch.setattr(httpx.HTTPTransport, 'handle_request', send)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, 'handle_async_request', async_send)


@pytest.fixture(scope="session")
def test_engine():
    schema = f"kc_test_{uuid4().hex}"
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    isolated = create_engine(engine.url, connect_args={"options": f"-csearch_path={schema}", "connect_timeout": 3})
    try:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with isolated.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            # Exercise the reverse migration only inside this fresh test schema.
            command.downgrade(config, "base")
            command.upgrade(config, "head")
        with Session(isolated) as db:
            seed_demo(db)
        yield isolated
    finally:
        isolated.dispose()
        assert schema.startswith("kc_test_") and len(schema) == 40
        with engine.begin() as connection:
            # DDL cleanup can exceed the API's short statement timeout on a
            # busy development machine. Bound lock waits separately.
            connection.execute(text("SET LOCAL lock_timeout = '5s'"))
            connection.execute(text("SET LOCAL statement_timeout = '30s'"))
            connection.execute(DropSchema(schema, cascade=True))


@pytest.fixture
def database(test_engine):
    with test_engine.connect() as connection:
        transaction = connection.begin()
        def dependency():
            with Session(connection, join_transaction_mode="create_savepoint") as db:
                yield db
        app.dependency_overrides[get_db] = dependency
        try:
            yield connection
        finally:
            app.dependency_overrides.clear()
            transaction.rollback()


@pytest.fixture
def clients(database):
    with TestClient(app) as household, TestClient(app) as cook, TestClient(app) as other:
        clients = {"household": household, "cook": cook, "other": other}
        for account, client in clients.items():
            response = client.post("/api/auth/login", json={"email": f"{account}@kitchen.demo", "password": DEMO_PASSWORD})
            assert response.status_code == 200, response.text
            client.household_id = response.json()["households"][0]["id"]
            client.test_connection = database
        yield clients
