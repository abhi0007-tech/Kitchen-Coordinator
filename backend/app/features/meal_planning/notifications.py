"""A cook's inbox over the household's existing meal requests."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.auth import require_household
from app.features.households.models import Household
from app.features.meal_planning.models import DishRequestSeen, MealEntry
from app.features.meal_planning.service import calendar_view


def request_inbox(db, household_id, user, now, start=None):
    require_household(household_id, user, db, action='requests.read')
    home = db.scalar(select(Household).where(Household.id == household_id).with_for_update(read=True))
    start = start or now.astimezone(ZoneInfo(home.timezone)).date()
    try:
        end = start + timedelta(days=30)
    except OverflowError:
        raise HTTPException(422, 'Choose an earlier notification start date.') from None
    rows = db.execute(select(MealEntry, DishRequestSeen.request_revision).outerjoin(
        DishRequestSeen, (DishRequestSeen.meal_id == MealEntry.id) & (DishRequestSeen.user_id == user.id),
    ).where(MealEntry.household_id == household_id, MealEntry.meal_date.between(start, end),
            MealEntry.request_revision > 0, MealEntry.skipped.is_(False), MealEntry.completed_at.is_(None))
        .order_by(MealEntry.meal_date, MealEntry.slot)).all()
    meals = {(m['meal_date'], m['slot']): m for m in calendar_view(db, household_id, start, end)} if rows else {}
    items = []
    for entry, seen_revision in rows:
        meal = meals[(entry.meal_date, entry.slot)]
        if not meal['portions']:
            continue
        items.append({'meal_date': entry.meal_date, 'slot': entry.slot,
                      'request_revision': entry.request_revision, 'updated_at': entry.request_updated_at,
                      'requested_dishes': [{'id': r['id'], 'name': r['name']} for r in meal['requested_dishes']],
                      'portions': meal['portions'], 'serving_time': meal['serving_time'],
                      'unread': (seen_revision or 0) < entry.request_revision,
                      'menu_matches_request': bool(entry.requested_recipe_ids) and entry.requested_recipe_ids == [r['id'] for r in meal['menu']]})
    return {'items': items, 'unread_count': sum(item['unread'] for item in items), 'start': start, 'end': end}


def mark_request_seen(db, household_id, meal_date, slot, user, data):
    require_household(household_id, user, db, action='requests.seen')
    entry = db.scalar(select(MealEntry).where(MealEntry.household_id == household_id,
        MealEntry.meal_date == meal_date, MealEntry.slot == slot).execution_options(populate_existing=True))
    if not entry or not entry.request_revision:
        raise HTTPException(404, 'Dish request not found.')
    if data.expected_revision != entry.request_revision:
        raise HTTPException(409, 'The household changed this request. Refresh notifications before marking it read.')
    statement = insert(DishRequestSeen).values(meal_id=entry.id, user_id=user.id, request_revision=entry.request_revision)
    db.execute(statement.on_conflict_do_update(index_elements=['meal_id', 'user_id'],
                                              set_={'request_revision': entry.request_revision}))
