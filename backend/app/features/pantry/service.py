"""Measured pantry balances replace stock instead of adding it."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.auth import require_cook
from app.core.quantities import decimal_text
from app.core.revisions import check_revision
from app.features.pantry.coverage import pantry_token
from app.features.households.models import Household
from app.features.pantry.models import PantryBalance
from app.features.pantry.units import canonical


def pantry_view(row):
    result = {"id": row.id, "ingredient_key": row.ingredient_key, "unit": row.unit,
            "state": row.state, "quantity": None if row.quantity is None else decimal_text(row.quantity),
            "checked_at": row.checked_at}
    return {**result, 'version': pantry_token(result)}


def write_pantry(db, household_id, data, user, now):
    require_cook(household_id, user, db, action='pantry.write')
    db.scalar(select(Household).where(Household.id == household_id).with_for_update())
    key, unit, quantity = canonical(data.ingredient, data.unit, data.quantity)
    existing = db.scalar(select(PantryBalance).where(PantryBalance.household_id == household_id,
                         PantryBalance.ingredient_key == key, PantryBalance.unit == unit).execution_options(populate_existing=True))
    current = pantry_view(existing) if existing else {'version': pantry_token(None), 'state': 'needs_check', 'quantity': None}
    check_revision(data.expected_version, current,
                   unchanged=bool(existing and existing.state == data.state and existing.quantity == quantity), label='Pantry balance')
    values = {"state": data.state, "quantity": quantity}
    if data.state == "confirmed":
        values["checked_at"] = now
    statement = insert(PantryBalance).values(household_id=household_id, ingredient_key=key, unit=unit, **values)
    row_id = db.scalar(statement.on_conflict_do_update(
        constraint="uq_pantry_household_ingredient_unit", set_=values,
    ).returning(PantryBalance.id))
    return row_id
