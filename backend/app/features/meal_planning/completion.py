"""Shared completion transaction for strict usage and simple preparation status."""
from fastapi import HTTPException
from datetime import timezone
from sqlalchemy import select
from app.core.auth import require_cook
from app.core.revisions import check_revision
from app.core.quantities import decimal_text
from app.features.groceries.purchasing_service import lock_household, find_meal, meal_view, digest, meal_snapshot, usage_for
from app.features.groceries.purchasing_schemas import CompletionInput
from app.features.meal_planning.models import MealCompletion
from app.features.pantry.models import PantryBalance
from app.features.pantry.units import canonical


def finish_meal(db, household_id, meal_date, slot, data, user, now, *, estimated=False, request_payload=None):
    require_cook(household_id, user, db, action='meals.complete')
    lock_household(db, household_id)
    entry = find_meal(db, household_id, meal_date, slot)
    payload = request_payload or data.model_dump(mode='json')
    prior = db.scalar(select(MealCompletion).where(MealCompletion.household_id == household_id, MealCompletion.client_key == str(data.client_key)))
    if prior and (prior.meal_id != entry.id or prior.payload != payload):
        raise HTTPException(409, 'This completion action key already belongs to another action.')
    saved = db.scalar(select(MealCompletion).where(MealCompletion.meal_id == entry.id, MealCompletion.household_id == household_id))
    if saved:
        return {'completed_at': saved.completed_at.astimezone(timezone.utc), 'usage': saved.usage}
    meal = meal_view(db, household_id, entry)
    if entry.skipped or not meal['menu'] or meal['portions'] <= 0:
        raise HTTPException(422, 'Only an active meal with a saved menu can be completed.')
    if data.version != digest(meal_snapshot(meal)):
        raise HTTPException(409, 'Meal changed. Refresh actual ingredient usage before completing.')
    usage, seen, shortages, balances = [], set(), [], []
    expected = {(i['ingredient'], i['unit']) for i in usage_for(meal)}
    for item in data.usage:
        key, unit, quantity = canonical(item.ingredient, item.unit, item.quantity)
        if (key, unit) in seen or (key, unit) not in expected:
            raise HTTPException(422, 'Usage must list each menu ingredient exactly once in compatible units.')
        seen.add((key, unit))
        pantry = db.scalar(select(PantryBalance).where(PantryBalance.household_id == household_id,
                           PantryBalance.ingredient_key == key, PantryBalance.unit == unit))
        if quantity and (not pantry or pantry.state != 'confirmed' or pantry.quantity < quantity):
            shortages.append(f'{key}: need {decimal_text(quantity)} {unit}; confirmed stock ' + (decimal_text(pantry.quantity) if pantry and pantry.state == 'confirmed' else 'unknown'))
        usage.append({'ingredient': key, 'unit': unit, 'quantity': decimal_text(quantity)})
        balances.append((pantry, quantity))
    if seen != expected:
        raise HTTPException(422, 'Review every ingredient, using zero for any ingredient not used.')
    if shortages and not estimated:
        raise HTTPException(422, 'Insufficient confirmed stock. Correct pantry checks or actual usage: ' + '; '.join(shortages))
    for pantry, quantity in balances:
        if quantity:
            if pantry and pantry.state == 'confirmed' and pantry.quantity >= quantity:
                pantry.quantity -= quantity
            elif pantry and estimated:
                # An estimated prepared meal must not invent physical stock.
                pantry.state, pantry.quantity = 'needs_check', None
    entry.completed_at = now
    db.add(MealCompletion(meal_id=entry.id, household_id=household_id, client_key=str(data.client_key), usage=usage, payload=payload, completed_at=now))
    return {'completed_at': now.astimezone(timezone.utc), 'usage': usage}


def mark_prepared(db, household_id, day, slot, data, user, now):
    require_cook(household_id, user, db, action='meals.complete')
    lock_household(db, household_id)
    entry = find_meal(db, household_id, day, slot)
    payload = {'source': 'planned_recipe_estimate', **data.model_dump(mode='json')}
    prior = db.scalar(select(MealCompletion).where(MealCompletion.household_id == household_id,
                      MealCompletion.client_key == str(data.client_key)))
    if prior:
        if prior.meal_id != entry.id or prior.payload != payload:
            raise HTTPException(409, 'This preparation action key already belongs to another action.')
        return {'completed_at': prior.completed_at.astimezone(timezone.utc), 'usage': prior.usage}
    saved = db.get(MealCompletion, entry.id)
    if saved:
        return {'completed_at': saved.completed_at.astimezone(timezone.utc), 'usage': saved.usage}
    meal = meal_view(db, household_id, entry)
    check_revision(data.expected_version, meal, label='Meal')
    if meal['needs_review']:
        raise HTTPException(422, 'The menu conflicts with the meal rules. Ask the household to confirm suitable dishes.')
    return finish_meal(db, household_id, day, slot, CompletionInput(client_key=data.client_key,
        version=digest(meal_snapshot(meal)), usage=usage_for(meal)), user, now,
        estimated=True, request_payload=payload)
