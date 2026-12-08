"""Provider request compatibility using dummy credentials and a fake HTTP client."""
import json

import httpx
import pytest

from app.ai.schemas import Extraction
from app.integrations.llm import ProviderModel


@pytest.mark.parametrize('base_url, includes_store', [
    ('https://api.groq.com/openai/v1', False),
    ('https://api.openai.com/v1', True),
    ('https://api.groq.com.example.org/v1', True),
])
def test_structured_requests_for_groq_and_other_providers(monkeypatch, base_url, includes_store):
    monkeypatch.setenv('LLM_API_KEY', 'dummy-provider-key')
    monkeypatch.setenv('LLM_BASE_URL', base_url)
    monkeypatch.setenv('LLM_MODEL', 'openai/gpt-oss-20b')
    requests = []

    class Client:
        def __init__(self, **kwargs):
            assert kwargs['follow_redirects'] is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, *, headers, json):
            requests.append((url, headers, json))
            return httpx.Response(200, json={'choices': [{
                'finish_reason': 'stop', 'message': {'content': '{"pantry": []}'},
            }]}, request=httpx.Request('POST', url))

    monkeypatch.setattr('app.integrations.llm.httpx.Client', Client)
    result = ProviderModel().complete(Extraction, 'Return structured JSON.', {'messages': []})
    assert result.pantry == []
    assert len(requests) == 1
    url, headers, body = requests[0]
    assert url == base_url + '/chat/completions'
    assert headers == {'Authorization': 'Bearer dummy-provider-key'}
    assert ('store' in body) is includes_store
    if includes_store:
        assert body['store'] is False
    assert body['model'] == 'openai/gpt-oss-20b'
    assert body['response_format']['json_schema']['strict'] is False
    assert body['response_format']['json_schema']['schema'] == Extraction.model_json_schema()
    assert 'dummy-provider-key' not in json.dumps(body)
