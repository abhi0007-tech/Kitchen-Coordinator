import json

import httpx
from pydantic import BaseModel, ConfigDict

from evaluations.kitchen.capture import observe_output


class Output(BaseModel):
    model_config = ConfigDict(extra='forbid')
    quantity: int


def response(content, status=200):
    body = json.dumps({'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]}).encode()
    return httpx.Response(status, stream=httpx.ByteStream(body))


def test_invalid_synthetic_output_is_preserved_with_value_free_diagnostics():
    result = response('{"quantity":"invalid"}')
    entry = {}
    observe_output(result, Output, entry, 4096)
    assert not result.is_stream_consumed
    result.read()
    assert entry['provider_output']['content'] == '{"quantity":"invalid"}'
    assert entry['validation_errors'] == [{'type': 'int_parsing', 'loc': ['quantity']}]
    assert 'input' not in str(entry['validation_errors'])


def test_observer_does_not_store_provider_error_bodies_or_oversized_output():
    error = response('private-provider-error', 429)
    entry = {}
    observe_output(error, Output, entry, 4096)
    error.read()
    assert entry == {}
    large = response('x' * 100)
    observe_output(large, Output, entry, 20)
    assert len(large.read()) > 20
    assert entry == {'output_diagnostic': 'response_limit'}


def test_valid_output_and_original_stream_remain_usable():
    result = response('{"quantity":500}')
    entry = {}
    observe_output(result, Output, entry, 4096)
    result.read()
    assert result.json()['choices'][0]['message']['content'] == '{"quantity":500}'
    assert 'validation_errors' not in entry
