"""Server-side structured LLM client; credentials and raw errors stay private."""

import json
import logging
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import ceil, isfinite
from time import monotonic, sleep
from urllib.parse import urlsplit

import httpx

from app.core.config import ConfigurationError, get_settings


class ModelUnavailable(Exception):
    pass


logger = logging.getLogger('kitchen.model')
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(message)s'))
    logger.addHandler(handler)
FAILURE = 'The assistant could not finish this request. Your saved kitchen data is unchanged; use manual menu selection or retry.'


def retry_delay(response):
    """Honor Retry-After without exposing provider bodies or waiting unboundedly."""
    value = response.headers.get('retry-after', '')
    try:
        delay = float(value)
    except ValueError:
        try:
            delay = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            delay = 1.0
    return max(1.0, delay) if isfinite(delay) else 1.0


def rate_limit_error(delay):
    wait = f' in about {ceil(delay)} seconds' if delay <= 86400 else ' later'
    return ModelUnavailable('The AI provider is rate-limited. Please retry' + wait +
                            '. Your saved kitchen data is unchanged; manual dish selection is available.')


def redact_text(value, settings):
    # Context builders never supply stored credentials. Also guard against a
    # credential accidentally pasted into a user message or household note.
    for secret in (settings.llm_api_key, settings.database_url):
        if secret is not None:
            value = value.replace(secret.get_secret_value(), '[redacted]')
    value = re.sub(r'\b(?:gsk_|npg_|sk-)[A-Za-z0-9_-]{8,}', '[redacted]', value)
    value = re.sub(r'\bBearer\s+[A-Za-z0-9._~-]+', 'Bearer [redacted]', value, flags=re.I)
    value = re.sub(r'\b((?:invitation_?token|invite_?token|access_?token|api_?key|password|secret|token)\s*[:=]\s*)[^\s&?#"\']+',
                   r'\1[redacted]', value, flags=re.I)
    value = re.sub(r'(https?://|postgres(?:ql)?(?:\+psycopg)?://)[^\s/@]+:[^\s/@]+@', r'\1[redacted]@', value)
    return value


def redact_payload(value, settings):
    if isinstance(value, str):
        return redact_text(value, settings)
    if isinstance(value, list):
        return [redact_payload(item, settings) for item in value]
    if isinstance(value, dict):
        return {key: redact_payload(item, settings) for key, item in value.items()}
    return value


def token_usage(body):
    usage = body.get('usage', {})
    if not isinstance(usage, dict):
        return {}
    return {key: value for key, value in usage.items() if key in ('prompt_tokens', 'completion_tokens', 'total_tokens')
            and type(value) is int and 0 <= value <= 1_000_000_000}


class ProviderModel:
    mode = 'provider'

    def complete(self, schema, instructions, payload):
        try:
            settings = get_settings()
            key = settings.require_provider_key()
        except ConfigurationError as error:
            raise ModelUnavailable(f'The assistant is not configured. {error} Manual forms are available.') from None
        started = monotonic()
        deadline = started + settings.llm_timeout_seconds
        attempts, usage, status = 0, {}, 'failed'
        try:
            payload = redact_payload(payload, settings)
            request_body = {
                'model': settings.llm_model,
                'max_tokens': settings.llm_max_output_tokens,
                'messages': [{'role': 'system', 'content': instructions},
                             {'role': 'user', 'content': json.dumps(payload, default=str)}],
                'response_format': {'type': 'json_schema', 'json_schema': {
                    'name': schema.__name__, 'strict': False, 'schema': schema.model_json_schema()}},
            }
            # Groq's Chat Completions endpoint does not accept `store`.
            # Retain the explicit no-storage request for other compatible APIs.
            if urlsplit(settings.llm_base_url).hostname != 'api.groq.com':
                request_body['store'] = False
            encoded = json.dumps(request_body, default=str).encode('utf-8')
            if len(encoded) > settings.llm_max_input_bytes:
                raise ModelUnavailable('This request exceeds the assistant input limit. Shorten the request or choose dishes manually.')
            body = None
            for attempt in range(settings.llm_max_retries + 1):
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                attempts += 1
                try:
                    with httpx.Client(timeout=httpx.Timeout(min(5, remaining), connect=min(3, remaining)), follow_redirects=False) as client:
                        with client.stream('POST', settings.llm_base_url + '/chat/completions',
                            headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json', 'Accept-Encoding': 'identity'},
                            content=encoded) as response:
                            response.raise_for_status()
                            raw = bytearray()
                            for chunk in response.iter_bytes():
                                if len(raw) + len(chunk) > settings.llm_max_response_bytes or monotonic() >= deadline:
                                    raise ValueError('Model response limit')
                                raw.extend(chunk)
                            if monotonic() >= deadline:
                                raise TimeoutError()
                            body = json.loads(raw)
                    break
                except (httpx.TransportError, httpx.HTTPStatusError) as error:
                    if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 429:
                        delay = retry_delay(error.response)
                        # Retry only within the original deadline, leaving time
                        # for the next request. Never shorten the provider delay.
                        if attempt == settings.llm_max_retries or delay + 1 >= deadline - monotonic():
                            raise rate_limit_error(delay) from None
                        sleep(delay)
                        continue
                    retryable = isinstance(error, (httpx.ConnectError, httpx.TimeoutException)) or (
                        isinstance(error, httpx.HTTPStatusError) and error.response.status_code in (502, 503, 504))
                    if not retryable or attempt == settings.llm_max_retries or deadline - monotonic() <= 0.1:
                        raise
                    sleep(0.1)
            usage = token_usage(body)
            choice = body['choices'][0]
            if choice.get('finish_reason') != 'stop' or choice['message'].get('refusal'):
                raise ValueError('Incomplete or refused model response')
            if usage.get('completion_tokens', 0) > settings.llm_max_output_tokens:
                raise ValueError('Model output token limit')
            result = schema.model_validate_json(choice['message']['content'])
            status = 'ok'
            return result
        except ModelUnavailable:
            raise
        except Exception:
            # Do not return raw provider bodies, prompts, credential values or URLs.
            raise ModelUnavailable(FAILURE) from None
        finally:
            self.last_call = {'model': settings.llm_model, 'duration_ms': round((monotonic() - started) * 1000),
                              'attempts': attempts, 'status': status, 'usage': usage}
            # No messages, notes, recipe text, credentials, bodies or raw errors.
            logger.info('model_call %s', json.dumps(self.last_call, sort_keys=True))
