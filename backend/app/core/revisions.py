"""Stable server revisions for review and conditional writes (no secrets)."""

import hashlib
import json

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder


def digest(value):
    return hashlib.sha256(json.dumps(jsonable_encoder(value), sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def check_revision(expected, current, *, unchanged=False, label='Record'):
    # Older integrations retain unconditional PUT semantics. The first-party
    # forms send the read revision; AI uses its transaction-wide fingerprint.
    if expected is not None and expected != current['version'] and not unchanged:
        raise HTTPException(409, jsonable_encoder({'message': f'{label} changed. Reload the saved values before applying your edit.',
                                                  'current': current}))


def meal_revision(meal):
    return digest({key: value for key, value in meal.items()
                   if key not in ('version', 'schedule_note', 'cooking_tasks')})
