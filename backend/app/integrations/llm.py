"""Server-side structured LLM client; credentials and raw errors stay private."""

import json

import httpx

from app.core.config import ConfigurationError, get_settings


class ModelUnavailable(Exception):
    pass


class ProviderModel:
    mode = 'provider'

    def complete(self, schema, instructions, payload):
        try:
            settings = get_settings()
            key = settings.require_provider_key()
        except ConfigurationError as error:
            raise ModelUnavailable(f'The assistant is not configured. {error} Manual forms are available.') from None
        try:
            with httpx.Client(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
                response = client.post(settings.llm_base_url + '/chat/completions',
                    headers={'Authorization': f'Bearer {key}'}, json={
                        'model': settings.llm_model, 'store': False,
                        'messages': [{'role': 'system', 'content': instructions},
                                     {'role': 'user', 'content': json.dumps(payload, default=str)}],
                        'response_format': {'type': 'json_schema', 'json_schema': {
                            'name': schema.__name__, 'strict': False, 'schema': schema.model_json_schema()}},
                    })
            response.raise_for_status()
            if len(response.content) > 2_000_000:
                raise ValueError('Oversized model response')
            choice = response.json()['choices'][0]
            if choice.get('finish_reason') != 'stop' or choice['message'].get('refusal'):
                raise ValueError('Incomplete or refused model response')
            return schema.model_validate_json(choice['message']['content'])
        except Exception:
            # Do not return raw provider bodies, prompts, credential values or URLs.
            raise ModelUnavailable('The assistant could not finish this request. Your saved kitchen data is unchanged; use the manual forms or retry.') from None
