"""Bounded observation of synthetic successful responses, never provider errors."""
import json

import httpx
from pydantic import ValidationError


def observe_output(response, schema, entry, limit):
    """Tee the consumed stream without extra reads or changes to request behavior.

    The caller must redact the enclosing evidence before writing it. Only use
    this observer for synthetic evaluation payloads, never production logging.
    """
    if response.status_code != 200:
        return
    original = response.stream

    class ObservedStream(httpx.SyncByteStream):
        def __iter__(self):
            collected = bytearray()
            oversized = False
            for chunk in original:
                if len(collected) + len(chunk) <= limit and not oversized:
                    collected.extend(chunk)
                else:
                    oversized = True
                    collected.clear()
                yield chunk
            if oversized:
                entry['output_diagnostic'] = 'response_limit'
                return
            try:
                body = json.loads(collected)
                choice = body['choices'][0]
                content = choice['message'].get('content')
                entry['provider_output'] = {
                    'finish_reason': choice.get('finish_reason'),
                    'content': content,
                }
                if isinstance(content, str):
                    try:
                        schema.model_validate_json(content)
                    except ValidationError as error:
                        # Do not include input values, URLs or arbitrary exception text.
                        entry['validation_errors'] = [
                            {'type': item['type'], 'loc': list(item['loc'])}
                            for item in error.errors(include_url=False, include_input=False)
                        ]
            except (ValueError, KeyError, IndexError, TypeError):
                entry['output_diagnostic'] = 'invalid_response_envelope'

        def close(self):
            original.close()

    response.stream = ObservedStream()
