"""Serialized inventory and spending operations reused by manual and AI flows."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select

from app.core.auth import require_cook, require_household
from app.core.quantities import decimal_text
from app.core.revisions import check_revision, digest
from app.features.groceries.models import DeliveryReceipt, ExternalOrderLine, Purchase
from app.features.groceries.service import grocery_plan, order_view
from app.features.households.models import Household
from app.features.meal_planning.models import MealEntry, PartyPlan, PartyReview
from app.features.meal_planning.service import calendar_view
from app.features.pantry.models import PantryBalance
from app.features.pantry.units import canonical
from app.features.recipes.ingredients import meal_requirements


def lock_household(db, household_id):
    return db.scalar(select(Household).where(Household.id == household_id).with_for_update().execution_options(populate_existing=True))


def money(value):
    return format(value, '.2f')


def local_arrival(value, household):
    return value.replace(tzinfo=ZoneInfo(household.timezone)) if value and value.tzinfo is None else value


def find_meal(db, household_id, day=None, slot=None, meal_id=None):
    query = select(MealEntry).where(MealEntry.household_id == household_id)
    query = query.where(MealEntry.id == meal_id) if meal_id else query.where(MealEntry.meal_date == day, MealEntry.slot == slot)
    row = db.scalar(query)
    if row is None:
        raise HTTPException(404, 'Saved meal not found.')
    return row


def meal_view(db, household_id, entry):
    if entry.household_id != household_id:
        raise HTTPException(404, 'Saved meal not found.')
    return next(m for m in calendar_view(db, household_id, entry.meal_date, entry.meal_date) if m['slot'] == entry.slot)


def usage_for(meal):
    return [{'ingredient': key, 'unit': unit, 'quantity': decimal_text(value['quantity'])}
            for (key, unit), value in sorted(meal_requirements(meal).items())]


def meal_snapshot(meal):
    return jsonable_encoder({key: meal[key] for key in ('meal_date', 'slot', 'serving_time', 'portions', 'skipped', 'is_party', 'dietary_rule', 'dietary_tags', 'applicable_rules')} | {
        'menu': [{'id': dish['id'], 'name': dish['name']} for dish in meal['menu']], 'ingredients': usage_for(meal)})


def estimate_total(estimates):
    return sum((Decimal(line['estimated_cost']) for line in estimates if line['estimated_cost'] is not None), Decimal(0))


def party_state(db, household_id, entry):
    meal = meal_view(db, household_id, entry)
    plan = db.get(PartyPlan, entry.id)
    snapshot = meal_snapshot(meal) | {'budget': money(plan.budget) if plan else '0.00', 'shopping_estimates': plan.estimates if plan else []}
    version = digest(snapshot)
    reviews = db.scalars(select(PartyReview).where(PartyReview.meal_id == entry.id).order_by(PartyReview.id.desc())).all()
    current = next((r for r in reviews if r.version == version), None)
    latest = reviews[0] if reviews else None
    spent = db.scalar(select(func.coalesce(func.sum(Purchase.amount), 0)).where(Purchase.household_id == household_id, Purchase.meal_id == entry.id, Purchase.committed_at.is_not(None)))
    estimates = snapshot['shopping_estimates']
    total = estimate_total(estimates)
    def view(review):
        return {'id': review.id, 'version': review.version, 'snapshot': review.snapshot, 'status': review.status,
                'estimated_cost': money(estimate_total(review.snapshot['shopping_estimates'])),
                'missing_prices': [line['ingredient'] for line in review.snapshot['shopping_estimates'] if line['estimated_cost'] is None],
                'note': review.note, 'submitted_at': review.submitted_at, 'reviewed_at': review.reviewed_at,
                'approved_amount': money(review.approved_amount) if review.approved_amount is not None else None}
    return {'meal_id': entry.id, 'version': version, 'snapshot': snapshot, 'estimated_cost': money(total),
            'missing_prices': [e['ingredient'] for e in estimates if e['estimated_cost'] is None],
            'committed_cost': money(spent), 'remaining_budget': money(max(Decimal(0), Decimal(snapshot['budget']) - spent)),
            'status': current.status if current else 'needs_review',
            'review': view(current) if current else None,
            'changes': [key for key in snapshot if latest and latest.snapshot.get(key) != snapshot[key]],
            'history': [view(r) for r in reviews]}


def write_party_plan(db, household_id, meal_date, slot, data, user, *, owner_budget=False):
    if owner_budget:
        require_household(household_id, user, db, action='party.budget')
    else:
        require_cook(household_id, user, db, action='party.plan')
    lock_household(db, household_id)
    entry = find_meal(db, household_id, meal_date, slot)
    if entry.completed_at or not entry.is_party or entry.skipped:
        raise HTTPException(422, 'Choose an active party meal first.')
    estimates = []
    seen = set()
    for line in data.estimates:
        key, unit, quantity = canonical(line.ingredient, line.unit, line.quantity)
        if (key, unit) in seen:
            raise HTTPException(422, 'Combine repeated ingredient estimates first.')
        seen.add((key, unit))
        estimates.append({'ingredient': key, 'unit': unit, 'quantity': decimal_text(quantity),
                          'estimated_cost': None if line.estimated_cost is None else money(line.estimated_cost)})
    # Omitted prices stay visible; an empty form cannot imply a free party.
    from app.features.groceries.calculation import for_meal
    start = meal_date - timedelta(days=1) if meal_date > date.min else meal_date
    groceries = grocery_plan(db, household_id, start, meal_date)
    for item in for_meal(groceries, meal_date, slot):
        if Decimal(item['remaining_to_buy']) > 0 and (item['ingredient_key'], item['unit']) not in seen:
            estimates.append({'ingredient': item['ingredient_key'], 'unit': item['unit'],
                              'quantity': item['remaining_to_buy'], 'estimated_cost': None})
    plan = db.get(PartyPlan, entry.id)
    estimates = sorted(estimates, key=lambda e: (e['ingredient'], e['unit']))
    if data.expected_version is not None:
        current = party_state(db, household_id, entry)
        check_revision(data.expected_version, current,
                       unchanged=bool(plan and plan.budget == data.budget and plan.estimates == estimates), label='Party plan')
    if not plan:
        plan = PartyPlan(meal_id=entry.id)
        db.add(plan)
    plan.budget, plan.estimates = data.budget, estimates
    db.flush()
    result = party_state(db, household_id, entry)
    return result


def week_bounds(household, now):
    local = now.astimezone(ZoneInfo(household.timezone))
    start = datetime.combine(local.date() - timedelta(days=local.weekday()), datetime.min.time(), tzinfo=local.tzinfo)
    return start, start + timedelta(days=7)


def committed_week(db, household, now):
    start, end = week_bounds(household, now)
    return db.scalar(select(func.coalesce(func.sum(Purchase.amount), 0)).where(Purchase.household_id == household.id, Purchase.committed_at >= start, Purchase.committed_at < end))


def unpriced_history(db, household_id):
    return db.scalar(select(func.count()).select_from(ExternalOrderLine).where(
        ExternalOrderLine.household_id == household_id, ExternalOrderLine.purchase_id.is_(None),
        ExternalOrderLine.actual_cost.is_(None)))


def purchase_reasons(db, household, row, now):
    reasons, blockers = [], []
    if row.amount > household.per_order_limit:
        reasons.append('Per-order spending limit')
    if committed_week(db, household, now) + row.amount > household.weekly_limit:
        reasons.append('Weekly spending limit (including committed purchases)')
    if unpriced_history(db, household.id):
        reasons.append('Unpriced legacy order history: owner review needed for weekly spending')
    if row.meal_id:
        entry = find_meal(db, household.id, meal_id=row.meal_id)
        state = party_state(db, household.id, entry)
        if entry.completed_at or not entry.is_party or entry.skipped or state['status'] != 'approved' or row.party_version != state['version']:
            blockers.append('Fresh owner review of the current party plan is required')
        else:
            spent = Decimal(state['committed_cost'])
            if spent + row.amount > Decimal(state['review']['approved_amount']):
                blockers.append('Approved party amount exceeded; revise and resubmit the party plan')
            if spent + row.amount > Decimal(state['snapshot']['budget']):
                blockers.append('Remaining party budget exceeded; revise and resubmit the party plan')
    return reasons, blockers


def purchase_view(db, household, row, now):
    if row.household_id != household.id:
        raise HTTPException(404, 'Purchase not found.')
    reasons, blockers = purchase_reasons(db, household, row, now) if not row.committed_at else ([], [])
    return {'id': row.id, 'version': digest(row.payload), 'payload': row.payload, 'amount': money(row.amount), 'currency': 'INR',
            'proposed_amount': money(row.amount), 'approved_amount': money(row.amount) if row.approved_at else None,
            'actual_cost': money(row.amount) if row.committed_at else None,
            'status': row.status, 'approved_at': row.approved_at, 'committed_at': row.committed_at,
            'approval_required': reasons if row.approved_at is None else [], 'blocking_reasons': blockers,
            'lines': [order_view(line) for line in db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.household_id == household.id, ExternalOrderLine.purchase_id == row.id).order_by(ExternalOrderLine.id))]}


def find_purchase(db, household_id, purchase_id):
    row = db.scalar(select(Purchase).where(Purchase.household_id == household_id, Purchase.id == purchase_id))
    if row is None:
        raise HTTPException(404, 'Purchase not found.')
    return row


def write_receipt(db, household_id, order_id, data, user, now):
    require_household(household_id, user, db, action='receipts.write')
    house = lock_household(db, household_id)
    row = db.scalar(select(ExternalOrderLine).where(ExternalOrderLine.id == order_id, ExternalOrderLine.household_id == household_id))
    if row is None:
        raise HTTPException(404, 'Order line not found.')
    payload = data.model_dump(mode='json')
    prior = db.scalar(select(DeliveryReceipt).where(DeliveryReceipt.household_id == household_id, DeliveryReceipt.client_key == str(data.client_key)))
    if prior:
        if prior.order_id != order_id or prior.payload != payload:
            raise HTTPException(409, 'This receipt action key was already used for another delivery.')
        return {'receipt_id': prior.id, 'order': order_view(row), 'received_at': prior.received_at}
    if row.status == 'cancelled' or data.quantity > row.outstanding_quantity:
        raise HTTPException(422, 'Received quantity exceeds the outstanding order quantity.')
    if data.quantity:
        pantry = db.scalar(select(PantryBalance).where(PantryBalance.household_id == household_id,
                           PantryBalance.ingredient_key == row.ingredient_key, PantryBalance.unit == row.unit))
        if not pantry or pantry.state != 'confirmed':
            raise HTTPException(422, f'Check the existing {row.ingredient_key} pantry balance first (including zero).')
        pantry.quantity += data.quantity
        pantry.checked_at = now
    row.received_quantity += data.quantity
    row.outstanding_quantity -= data.quantity
    if data.remainder == 'cancelled':
        row.cancelled_quantity += row.outstanding_quantity
        row.outstanding_quantity, row.status = Decimal(0), 'cancelled'
    elif data.remainder == 'delayed':
        row.expected_arrival = local_arrival(data.expected_arrival, house)
    elif data.expected_arrival is not None:
        row.expected_arrival = local_arrival(data.expected_arrival, house)
    receipt = DeliveryReceipt(household_id=household_id, order_id=row.id, client_key=str(data.client_key), payload=payload, received_at=now)
    db.add(receipt)
    db.flush()
    result = {'receipt_id': receipt.id, 'order': order_view(row), 'received_at': receipt.received_at}
    return result
