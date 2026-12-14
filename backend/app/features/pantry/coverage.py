"""Meal-only coverage tokens; unmeasured leftovers never become shared stock."""

from decimal import Decimal
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.quantities import decimal_text
from app.features.pantry.models import MealIngredientCoverage
from app.features.recipes.ingredients import meal_requirements


def token(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()


def requirements(meal):
    result = meal_requirements(meal)
    for value in result.values():
        value['token'] = token({'portions': meal['portions'], 'dishes': value['dishes']})
    return result


def pantry_token(row):
    return token(None if row is None else {'id': row['id'], 'state': row['state'],
                 'quantity': None if row['quantity'] is None else decimal_text(Decimal(row['quantity'])),
                 'checked_at': row['checked_at']})


def save_coverage(db, household_id, meal_id, ingredient, unit, quantity, requirement_token, balance, now):
    """Shared by manual checks and confirmed AI proposals; never add physical stock."""
    values = {'required_quantity': Decimal(quantity), 'requirement_token': requirement_token,
              'pantry_token': pantry_token(balance), 'checked_at': now}
    db.execute(insert(MealIngredientCoverage).values(meal_id=meal_id, household_id=household_id,
        ingredient_key=ingredient, unit=unit, **values).on_conflict_do_update(
            constraint='uq_meal_ingredient_coverage', set_=values))


def coverage_views(db, household_id, meals, pantry):
    by_id = {meal['id']: meal for meal in meals if meal['id']}
    balances = {(row['ingredient_key'], row['unit']): row for row in pantry}
    result = []
    for row in db.scalars(select(MealIngredientCoverage).where(MealIngredientCoverage.household_id == household_id)):
        meal = by_id.get(row.meal_id)
        if meal is None:
            continue
        key = (row.ingredient_key, row.unit)
        required = requirements(meal).get(key)
        balance = balances.get(key)
        current = bool(required and required['token'] == row.requirement_token
                       and pantry_token(balance) == row.pantry_token and not meal['skipped'] and not meal['completed_at'])
        status = 'measured_stock_applies' if balance and balance['state'] == 'confirmed' else 'covered_for_meal' if current else 'needs_recheck'
        result.append({'meal_id': row.meal_id, 'meal_date': meal['meal_date'], 'slot': meal['slot'],
                       'ingredient_key': row.ingredient_key, 'unit': row.unit,
                       'quantity': decimal_text(row.required_quantity), 'checked_at': row.checked_at,
                       'status': status, 'valid': status == 'covered_for_meal'})
    return result
