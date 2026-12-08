"""Atomic, cross-process usage limits, independent of kitchen-data commits."""

from datetime import timezone

from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ai.models import AIUsageWindow
from app.core.config import get_settings


def reserve_calls(db, household_id, user_id, now, amount):
    settings = get_settings()
    if not 1 <= amount <= 2:
        raise ValueError('Invalid provider-attempt reservation.')
    window = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    scopes = [('global', settings.ai_global_calls_per_hour),
              (f'household:{household_id}', settings.ai_household_calls_per_hour),
              (f'user:{user_id}', settings.ai_user_calls_per_hour)]
    # An Engine gives production requests an independent transaction: failed
    # provider/draft requests cannot refund attempted work. A supplied test
    # Connection keeps all metering inside the disposable test transaction.
    with Session(db.get_bind(), join_transaction_mode='create_savepoint') as meter:
        for key, limit in scopes:
            if amount > limit:
                raise exceeded()
            statement = insert(AIUsageWindow).values(scope_key=key, window_start=window, reserved_calls=amount)
            count = meter.scalar(statement.on_conflict_do_update(
                index_elements=[AIUsageWindow.scope_key, AIUsageWindow.window_start],
                set_={'reserved_calls': AIUsageWindow.reserved_calls + amount},
                where=AIUsageWindow.reserved_calls <= limit - amount,
            ).returning(AIUsageWindow.reserved_calls))
            if count is None:
                raise exceeded()
        meter.commit()


def exceeded():
    return HTTPException(429, 'Assistant usage limit reached for this hour. Use manual menu selection or try again next hour.',
                         headers={'Retry-After': '3600'})
