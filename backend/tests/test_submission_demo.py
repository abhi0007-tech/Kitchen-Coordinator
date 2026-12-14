"""Reproducible submission data, isolated from existing households and sessions."""
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.clock import current_time
from app.features.households.models import Household
from app.main import app


@pytest.mark.parametrize('day', [3, 4, 5, 6, 7, 8, 9])
def test_submission_seed_every_weekday_is_private_and_resumable(database, day):
    now = datetime(2030, 1, day, 8, tzinfo=timezone.utc)
    app.dependency_overrides[current_time] = lambda: now
    with TestClient(app) as reviewer, TestClient(app) as independent:
        with Session(database) as db:
            before = db.scalar(select(func.count()).select_from(Household))
        response = reviewer.post('/api/demo/start?scenario=submission', json={})
        assert response.status_code == 200, response.text
        user = response.json(); home = user['households'][0]; base = f'/api/households/{home["id"]}'
        assert home['demo']['member_count'] == 3
        settings = reviewer.get(base + '/settings').json()
        assert [p['name'] for p in settings['members']] == ['Anita', 'Rahul', 'Meera']
        assert len(settings['cooks']) == 1
        today = reviewer.get(base + '/schedule').json()['days'][0]
        lunch = next(m for m in today['meals'] if m['slot'] == 'lunch')
        dinner = next(m for m in today['meals'] if m['slot'] == 'dinner')
        assert not lunch['menu'] and not lunch['skipped'] and lunch['portions'] == 3
        assert dinner['menu'] and dinner['portions'] == 2
        assert len(dinner['absent_diner_ids']) == 1
        birthday = reviewer.get(base + f'/meals/{home["demo"]["saturday"]}/dinner').json()
        assert birthday['meal_date'] > today['date'] and birthday['is_party']
        assert birthday['portions'] == 6 and 'birthday' in birthday['dietary_rule']
        assert [r['slug'] for r in birthday['menu']] == ['dal-tadka', 'jeera-rice']
        purchases = reviewer.get(base + '/purchases').json()
        assert len(purchases) == 1 and purchases[0]['approval_required']
        assert not purchases[0]['committed_at']
        assert reviewer.post('/api/demo/start?scenario=submission', json={}).json()['id'] == user['id']
        assert len(reviewer.get(base + '/purchases').json()) == 1
        assert reviewer.post('/api/demo/role', json={'role': 'cook'}).status_code == 200
        assert reviewer.get(base + f'/meals/{birthday["meal_date"]}/dinner').json() == birthday
        second = independent.post('/api/demo/start?scenario=submission', json={}).json()
        assert second['households'][0]['id'] != home['id']
        assert independent.get(base + '/purchases').status_code == 404
        assert independent.put(base + f'/meals/{birthday["meal_date"]}/dinner', json={'guest_count': 99}).status_code == 404
        with Session(database) as db:
            assert db.scalar(select(func.count()).select_from(Household)) == before + 2
