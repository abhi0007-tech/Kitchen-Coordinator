"""Persistent, per-cook notifications reuse the saved household dish request."""
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.clock import current_time
from app.features.households.models import Membership, User
from app.main import app
from app.seed import DEMO_PASSWORD
from test_dish_requests import meal_path, recipes, request


@pytest.fixture
def kitchen(clients):
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 3, 6, tzinfo=timezone.utc)
    return clients


def inbox(client, household_id=None):
    return client.get(f'/api/households/{household_id or client.household_id}/dish-requests')


def seen(client, revision, household_id=None):
    path = meal_path(client) if household_id is None else meal_path(client).replace(str(client.household_id), str(household_id), 1)
    return client.post(path + '/dish-request/seen', json={'expected_revision': revision})


def test_notification_retry_read_and_changed_request(kitchen):
    home, cook = kitchen['household'], kitchen['cook']
    ids = recipes(home)
    assert inbox(cook).json()['unread_count'] == 0
    saved = request(home, [ids['vegetable-poha']]).json()
    assert saved['request_revision'] == 1 and saved['menu'] == []
    data = inbox(cook).json()
    assert data['unread_count'] == 1 and data['items'][0]['requested_dishes'][0]['name'] == 'Vegetable poha'
    assert data['items'][0]['portions'] == 4 and data['items'][0]['serving_time'] == '08:00:00'
    assert request(home, [ids['vegetable-poha']]).json()['request_revision'] == 1
    assert seen(cook, 1).status_code == 200 and seen(cook, 1).status_code == 200
    assert inbox(cook).json()['unread_count'] == 0
    assert cook.get(meal_path(cook)).json()['version'] == saved['version']
    changed = request(home, [ids['besan-chilla']]).json()
    assert changed['request_revision'] == 2 and inbox(cook).json()['unread_count'] == 1
    assert seen(cook, 1).status_code == 409  # Old page cannot swallow a new request.
    assert inbox(cook).json()['unread_count'] == 1
    assert cook.get(meal_path(cook)).json()['menu'] == []


def test_clear_skip_and_menu_do_not_create_duplicate_notifications(kitchen):
    home, cook = kitchen['household'], kitchen['cook']
    choice = recipes(home)['besan-chilla']
    request(home, [choice])
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [choice]}).status_code == 200
    assert inbox(cook).json()['items'][0]['menu_matches_request']
    assert request(home, []).json()['request_revision'] == 2
    data = inbox(cook).json()
    assert len(data['items']) == 1 and data['items'][0]['requested_dishes'] == []
    assert home.get(meal_path(home)).json()['menu']  # A withdrawal does not erase the cook's menu.
    home.put(meal_path(home), json={'skipped': True})
    assert inbox(cook).json()['items'] == []


def test_notification_permissions_and_read_state_is_per_cook(kitchen, database):
    home, cook, other = kitchen['household'], kitchen['cook'], kitchen['other']
    request(home, [recipes(home)['besan-chilla']])
    assert inbox(home).status_code == 403 and seen(home, 1).status_code == 403
    assert inbox(other, home.household_id).status_code == 404
    assert seen(other, 1, home.household_id).status_code == 404
    user_id = cook.get('/api/auth/me').json()['id']
    email = f'notification-{uuid4().hex}@example.invalid'
    with Session(database, join_transaction_mode='create_savepoint') as db:
        second = User(name='Second cook', email=email, password_hash=db.get(User, user_id).password_hash)
        db.add(second); db.flush()
        db.add(Membership(household_id=home.household_id, user_id=second.id, role='cook'))
        db.commit()
    assert seen(cook, 1).status_code == 200
    with TestClient(app) as second:
        assert second.post('/api/auth/login', json={'email': email, 'password': DEMO_PASSWORD}).status_code == 200
        second.household_id = home.household_id
        assert inbox(second).json()['unread_count'] == 1
        assert seen(second, 1).status_code == 200
    with Session(database, join_transaction_mode='create_savepoint') as db:
        db.execute(delete(Membership).where(Membership.user_id == user_id, Membership.household_id == home.household_id))
        db.commit()
    assert inbox(cook).status_code == 404 and seen(cook, 1).status_code == 404
