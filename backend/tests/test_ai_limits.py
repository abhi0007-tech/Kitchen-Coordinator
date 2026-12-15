"""Bounded fake HTTP transport and shared, independently committed metering."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import logging
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.models import AIUsageWindow
from app.ai.dependencies import get_ai_model
from app.ai.routes import message as create_draft
from app.ai.schemas import Extraction, MessageInput
from app.ai.usage import reserve_calls
from app.features.households.models import Household, Membership, User
from app.integrations.llm import ModelUnavailable, ProviderModel
from app.main import app
from test_assistant import THURSDAY, assistant, model
from test_groceries import base, demo, meal_path, SATURDAY


@pytest.fixture
def transport(monkeypatch):
    monkeypatch.setenv('LLM_API_KEY', 'dummy-provider-key')
    monkeypatch.setenv('LLM_BASE_URL', 'https://provider.example/v1')
    # Production has its own safe metadata handler. Also capture it in pytest.
    monkeypatch.setattr(logging.getLogger('kitchen.model'), 'propagate', True)
    original = httpx.Client
    def install(handler):
        monkeypatch.setattr('app.integrations.llm.httpx.Client', lambda **kwargs:
                            original(transport=httpx.MockTransport(handler), **kwargs))
    return install


def response(**changes):
    return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': '{"pantry": []}'}}],
                                    'usage': {'prompt_tokens': 10, 'completion_tokens': 4, 'total_tokens': 14}, **changes})


def test_retries_limits_usage_and_notes_never_logged(transport, caplog):
    requests = []
    def handler(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(503)
        return response()
    transport(handler)
    caplog.set_level(logging.INFO, logger='kitchen.model')
    private_note = 'PRIVATE_HOUSEHOLD_NOTE'
    model = ProviderModel()
    model.complete(Extraction, 'Structured only.', {'note': private_note, 'message': 'key=dummy-provider-key; invite_token=private-invite-token'})
    assert len(requests) == 2
    payload = json.loads(requests[-1].content)
    assert payload['max_tokens'] == 2048
    assert private_note in payload['messages'][1]['content']  # Notes are user data, never system instructions.
    assert 'dummy-provider-key' not in payload['messages'][1]['content']
    assert 'private-invite-token' not in payload['messages'][1]['content']
    assert private_note not in caplog.text and 'dummy-provider-key' not in caplog.text
    assert 'model_call' in caplog.text and 'total_tokens' in caplog.text
    assert model.last_call['attempts'] == 2 and model.last_call['usage']['total_tokens'] == 14
    assert model.last_call['duration_ms'] >= 0 and model.last_call['status'] == 'ok'


def test_timeout_bounded_and_redacted(transport, caplog):
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout('PRIVATE_NOTE dummy-provider-key', request=request)
    transport(handler)
    caplog.set_level(logging.INFO, logger='kitchen.model')
    with pytest.raises(ModelUnavailable, match='manual menu selection') as error:
        ProviderModel().complete(Extraction, 'Structured.', {})
    assert len(calls) == 2
    assert 'PRIVATE_NOTE' not in str(error.value) + caplog.text


@pytest.mark.parametrize('header,expected', [('2', 2), ('invalid', 1), ('-3', 1)])
def test_rate_limit_retry_honors_delay_and_is_bounded(transport, monkeypatch, header, expected):
    calls, waits = [], []
    monkeypatch.setattr('app.integrations.llm.sleep', waits.append)
    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={'Retry-After': header}, text='PRIVATE_PROVIDER_BODY') if len(calls) == 1 else response()
    transport(handler)
    model = ProviderModel()
    model.complete(Extraction, 'Structured.', {})
    assert len(calls) == 2 and waits == [expected]
    assert model.last_call['status'] == 'ok'


@pytest.mark.parametrize('delay,retries,expected_calls', [('120', '1', 1), ('1', '0', 1), ('1', '1', 2)])
def test_rate_limit_does_not_exceed_deadline_or_retry_limit(transport, monkeypatch, delay, retries, expected_calls):
    calls, waits = [], []
    monkeypatch.setenv('LLM_MAX_RETRIES', retries)
    monkeypatch.setattr('app.integrations.llm.sleep', waits.append)
    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={'Retry-After': delay}, text='PRIVATE_PROVIDER_BODY')
    transport(handler)
    with pytest.raises(ModelUnavailable, match='rate-limited') as error:
        ProviderModel().complete(Extraction, 'Structured.', {})
    assert len(calls) == expected_calls
    assert len(waits) == expected_calls - 1
    assert 'PRIVATE_PROVIDER_BODY' not in str(error.value)


def test_retry_after_http_date():
    from datetime import datetime, timezone
    from email.utils import format_datetime
    from app.integrations.llm import retry_delay
    delay = retry_delay(httpx.Response(429, headers={'Retry-After': format_datetime(datetime.now(timezone.utc) + timedelta(seconds=30))}))
    assert 28 <= delay <= 30


@pytest.mark.parametrize('case', ['input', 'response', 'invalid_json', 'schema', 'tokens', 'refusal', 'unauthorized'])
def test_invalid_or_oversized_requests_have_no_unbounded_retries(transport, monkeypatch, case):
    calls = []
    def handler(request):
        calls.append(request)
        if case == 'response':
            return httpx.Response(200, content=b'x' * 64001)
        if case == 'invalid_json':
            return httpx.Response(200, content=b'not json')
        if case == 'schema':
            return response(choices=[{'finish_reason': 'stop', 'message': {'content': '{"purchase": true}'}}])
        if case == 'tokens':
            return response(usage={'completion_tokens': 2049})
        if case == 'refusal':
            return response(choices=[{'finish_reason': 'stop', 'message': {'refusal': 'Private refusal'}}])
        return httpx.Response(401)
    transport(handler)
    with pytest.raises(ModelUnavailable):
        ProviderModel().complete(Extraction, 'Structured.', {'text': 'x' * 50000} if case == 'input' else {})
    assert len(calls) == (0 if case == 'input' else 1)


def test_provider_timeout_keeps_manual_menu_available(demo, model):
    _, cook, _ = demo
    before = cook.get(meal_path(cook)).json()
    model.responses.extend([{'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner'}]}, ModelUnavailable('Provider timeout. Use manual menu selection.')])
    result = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()), 'message': 'Suggest dinner.',
        'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert result.status_code == 503
    assert cook.get(meal_path(cook)).json() == before
    selected = [recipe['id'] for recipe in before['menu']]
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': selected, 'expected_version': before['version']}).status_code == 200


def test_real_adapter_planning_timeout_with_fake_transport(demo, transport):
    home, cook, _ = demo
    calls = []
    def handler(request):
        body = json.loads(request.content)
        calls.append(body['response_format']['json_schema']['name'])
        if calls[-1] == 'Extraction':
            return response(choices=[{'finish_reason': 'stop', 'message': {'content': json.dumps({
                'menu_requests': [{'date_text': SATURDAY, 'slot': 'dinner'}]})}}])
        raise httpx.ReadTimeout('private provider error', request=request)
    transport(handler)
    app.dependency_overrides[get_ai_model] = ProviderModel
    before = home.get(meal_path(home)).json()
    stock = cook.get(base(cook) + '/pantry').json()
    result = cook.post(assistant(cook) + '/drafts', json={'client_key': str(uuid4()), 'message': 'Suggest dinner.',
        'context': {'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}})
    assert result.status_code == 503 and 'manual menu selection' in result.text
    assert calls == ['Extraction', 'MenuOutput', 'MenuOutput']
    assert home.get(meal_path(home)).json() == before
    assert cook.get(base(cook) + '/pantry').json() == stock
    assert cook.put(meal_path(cook) + '/menu', json={'recipe_ids': [r['id'] for r in before['menu']]}).status_code == 200


def test_no_retry_when_disabled_and_timeout_configuration(transport, monkeypatch):
    monkeypatch.setenv('LLM_MAX_RETRIES', '0')
    calls = []
    def handler(request):
        calls.append(request)
        assert 0 < request.extensions['timeout']['connect'] <= 3
        assert 0 < request.extensions['timeout']['read'] <= 5
        return httpx.Response(503)
    transport(handler)
    with pytest.raises(ModelUnavailable):
        ProviderModel().complete(Extraction, 'Structured.', {})
    assert len(calls) == 1


def test_usage_limits_survive_failure_and_are_shared_between_processes(test_engine, monkeypatch):
    # Engine-bound sessions commit metering separately even if draft work fails.
    monkeypatch.setenv('AI_USER_CALLS_PER_HOUR', '2')
    monkeypatch.setenv('AI_GLOBAL_CALLS_PER_HOUR', '10000')
    monkeypatch.setenv('AI_HOUSEHOLD_CALLS_PER_HOUR', '1000')
    with Session(test_engine) as db:
        original = db.scalar(select(User).where(User.email == 'cook@kitchen.demo'))
        user = User(name='Metered cook', email=f'{uuid4()}@kitchen.test', password_hash=original.password_hash)
        house = Household(name='Usage limit test'); db.add_all([user, house]); db.flush()
        uid, hid = user.id, house.id
        db.add(Membership(household_id=hid, user_id=uid, role='cook')); db.commit()
    class FailedModel:
        mode = 'provider'
        calls = 0
        def complete(self, *args):
            self.calls += 1
            raise ModelUnavailable('Unavailable. Manual menu selection is available.')
    failed = FailedModel()
    for expected in (503, 429):
        with Session(test_engine) as db:
            with pytest.raises(HTTPException) as error:
                create_draft(hid, MessageInput(client_key=uuid4(), message='Suggest dinner.', context={'surface': 'meal', 'meal_date': SATURDAY, 'slot': 'dinner'}),
                             now=THURSDAY, user=db.get(User, uid), db=db, model=failed)
            assert error.value.status_code == expected
            db.rollback()
    assert failed.calls == 1
    with Session(test_engine) as db:
        assert db.scalar(select(AIUsageWindow.reserved_calls).where(AIUsageWindow.scope_key == f'user:{uid}', AIUsageWindow.window_start == THURSDAY.replace(minute=0))) == 2
        reserve_calls(db, hid, uid, THURSDAY + timedelta(hours=1), 1)


def test_concurrent_usage_reservations_cannot_both_claim_last_call(test_engine, monkeypatch):
    monkeypatch.setenv('AI_USER_CALLS_PER_HOUR', '1')
    monkeypatch.setenv('AI_GLOBAL_CALLS_PER_HOUR', '10000')
    uid, hid = uuid4().int % 1_000_000_000, uuid4().int % 1_000_000_000
    barrier = Barrier(2)
    def reserve(_):
        with Session(test_engine) as db:
            barrier.wait(timeout=10)
            try:
                reserve_calls(db, hid, uid, THURSDAY, 1)
                return 200
            except HTTPException as error:
                return error.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve, range(2))) == [200, 429]


@pytest.mark.parametrize('scope', ['household', 'global'])
def test_shared_household_and_global_limits_rollback_partial_reservations(test_engine, monkeypatch, scope):
    monkeypatch.setenv('AI_GLOBAL_CALLS_PER_HOUR', '1' if scope == 'global' else '10000')
    monkeypatch.setenv('AI_HOUSEHOLD_CALLS_PER_HOUR', '1' if scope == 'household' else '1000')
    uid, hid = uuid4().int % 1_000_000_000, uuid4().int % 1_000_000_000
    now = THURSDAY + timedelta(days=200 if scope == 'global' else 201)
    with Session(test_engine) as db:
        reserve_calls(db, hid, uid, now, 1)
        with pytest.raises(HTTPException) as error:
            reserve_calls(db, hid if scope == 'household' else hid + 1, uid + 1, now, 1)
        assert error.value.status_code == 429
        assert db.scalar(select(AIUsageWindow.reserved_calls).where(AIUsageWindow.scope_key == 'global', AIUsageWindow.window_start == now.replace(minute=0))) == 1
        assert db.scalar(select(AIUsageWindow.reserved_calls).where(AIUsageWindow.scope_key == f'user:{uid + 1}', AIUsageWindow.window_start == now.replace(minute=0))) is None
