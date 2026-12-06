"""Serialized household inventory and spending actions; monetary values are INR decimals.

Every writer takes the household row first, including the existing planning writers.
That lock spans version checks, weekly spending, inventory and the final commit.
No HTTP response or browser retry is used as the source of transaction identity.
"""
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from uuid import uuid5, NAMESPACE_URL
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.auth import current_user, require_household
from app.database import get_db
from app.groceries import grocery_plan, order_view, require_cook
from app.ingredients import canonical
from app.models import (Household, MealEntry, PartyPlan, PartyReview, Purchase,
                        ExternalOrderLine, PantryBalance, DeliveryReceipt, MealCompletion, User)
from app.planning import calendar_view, current_time
from app.purchasing_schemas import (LimitsInput, PartyInput, ReviewInput, PurchaseInput,
                                   PurchaseApproval, ReceiptInput, CompletionInput)
from app.recipes import decimal_text
from app.schemas import Slot

router = APIRouter(prefix='/api/households/{household_id}', tags=['Purchases and completion'])


def digest(value):
    return hashlib.sha256(json.dumps(jsonable_encoder(value), sort_keys=True, separators=(',', ':')).encode()).hexdigest()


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
    return next(m for m in calendar_view(db, household_id, entry.meal_date, entry.meal_date) if m['slot'] == entry.slot)


def usage_for(meal):
    totals = {}
    with localcontext() as context:
        context.prec = 50
        for dish in meal['menu']:
            for item in dish['ingredients']:
                key, unit, quantity = canonical(item['name'], item['unit'], Decimal(item['quantity']))
                totals[key, unit] = totals.get((key, unit), Decimal(0)) + quantity
    return [{'ingredient': key, 'unit': unit, 'quantity': decimal_text(quantity)} for (key, unit), quantity in sorted(totals.items())]


def meal_snapshot(meal):
    return jsonable_encoder({key: meal[key] for key in ('meal_date', 'slot', 'serving_time', 'portions', 'skipped', 'is_party', 'dietary_rule', 'dietary_tags', 'applicable_rules')} | {
        'menu': [{'id': dish['id'], 'name': dish['name']} for dish in meal['menu']], 'ingredients': usage_for(meal)})


def party_state(db, household_id, entry):
    meal = meal_view(db, household_id, entry)
    plan = db.get(PartyPlan, entry.id)
    snapshot = meal_snapshot(meal) | {'budget': money(plan.budget) if plan else '0.00', 'shopping_estimates': plan.estimates if plan else []}
    version = digest(snapshot)
    reviews = db.scalars(select(PartyReview).where(PartyReview.meal_id == entry.id).order_by(PartyReview.id.desc())).all()
    current = next((r for r in reviews if r.version == version), None)
    latest = reviews[0] if reviews else None
    spent = db.scalar(select(func.coalesce(func.sum(Purchase.amount), 0)).where(Purchase.meal_id == entry.id, Purchase.committed_at.is_not(None)))
    estimates = snapshot['shopping_estimates']
    total = sum((Decimal(e['estimated_cost']) for e in estimates if e['estimated_cost'] is not None), Decimal(0))
    def view(review):
        return {'id': review.id, 'version': review.version, 'snapshot': review.snapshot, 'status': review.status,
                'note': review.note, 'submitted_at': review.submitted_at, 'reviewed_at': review.reviewed_at,
                'approved_amount': money(review.approved_amount) if review.approved_amount is not None else None}
    return {'meal_id': entry.id, 'version': version, 'snapshot': snapshot, 'estimated_cost': money(total),
            'missing_prices': [e['ingredient'] for e in estimates if e['estimated_cost'] is None],
            'committed_cost': money(spent), 'remaining_budget': money(max(Decimal(0), Decimal(snapshot['budget']) - spent)),
            'status': current.status if current else 'needs_review',
            'review': view(current) if current else None,
            'changes': [key for key in snapshot if latest and latest.snapshot.get(key) != snapshot[key]],
            'history': [view(r) for r in reviews]}


@router.get('/meals/{meal_date}/{slot}/party')
def read_party(household_id: int, meal_date: date, slot: Slot, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    entry = find_meal(db, household_id, meal_date, slot)
    state = party_state(db, household_id, entry)
    start = meal_date - timedelta(days=1) if meal_date > date.min else meal_date
    groceries = grocery_plan(db, household_id, start, meal_date, focus=(meal_date, slot))
    from app.grocery_calculation import for_meal
    return state | {'additional_groceries': for_meal(groceries, meal_date, slot)}


@router.put('/meals/{meal_date}/{slot}/party')
def edit_party(household_id: int, meal_date: date, slot: Slot, data: PartyInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    result = write_party_plan(db, household_id, meal_date, slot, data, user)
    db.commit()
    return result


def write_party_plan(db, household_id, meal_date, slot, data, user, *, owner_budget=False):
    if owner_budget:
        require_household(household_id, user, db, edit=True)
    else:
        require_cook(household_id, user, db)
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
    from app.grocery_calculation import for_meal
    start = meal_date - timedelta(days=1) if meal_date > date.min else meal_date
    groceries = grocery_plan(db, household_id, start, meal_date)
    for item in for_meal(groceries, meal_date, slot):
        if Decimal(item['remaining_to_buy']) > 0 and (item['ingredient_key'], item['unit']) not in seen:
            estimates.append({'ingredient': item['ingredient_key'], 'unit': item['unit'],
                              'quantity': item['remaining_to_buy'], 'estimated_cost': None})
    plan = db.get(PartyPlan, entry.id)
    if not plan:
        plan = PartyPlan(meal_id=entry.id)
        db.add(plan)
    plan.budget, plan.estimates = data.budget, sorted(estimates, key=lambda e: (e['ingredient'], e['unit']))
    db.flush()
    result = party_state(db, household_id, entry)
    return result


@router.post('/meals/{meal_date}/{slot}/party/submit')
def submit_party(household_id: int, meal_date: date, slot: Slot, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db)
    lock_household(db, household_id)
    entry = find_meal(db, household_id, meal_date, slot)
    meal = meal_view(db, household_id, entry)
    if not entry.is_party or entry.completed_at or entry.skipped or not meal['menu'] or meal['needs_review'] or not db.get(PartyPlan, entry.id):
        raise HTTPException(422, 'Save a valid active party menu, budget and shopping estimates first.')
    state = party_state(db, household_id, entry)
    if state['review'] and state['review']['status'] == 'changes_requested':
        raise HTTPException(409, 'Update the plan or shopping estimates before resubmitting the requested changes.')
    if not state['review']:
        db.add(PartyReview(meal_id=entry.id, version=state['version'], snapshot=state['snapshot'], status='submitted', submitted_at=now))
    db.flush()
    result = party_state(db, household_id, entry)
    db.commit()
    return result


@router.post('/meals/{meal_date}/{slot}/party/review')
def review_party(household_id: int, meal_date: date, slot: Slot, data: ReviewInput, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, edit=True)
    lock_household(db, household_id)
    entry = find_meal(db, household_id, meal_date, slot)
    if entry.completed_at:
        raise HTTPException(409, 'A completed party retains its review history and cannot be reviewed again.')
    state = party_state(db, household_id, entry)
    if data.version != state['version']:
        raise HTTPException(409, jsonable_encoder({'message': 'The party changed. Review the current version.', 'current': state}))
    review = db.scalar(select(PartyReview).where(PartyReview.meal_id == entry.id, PartyReview.version == data.version))
    if not review:
        raise HTTPException(409, 'The cook must submit this version first.')
    amount = data.approved_amount if data.approved_amount is not None else Decimal(state['estimated_cost'])
    if data.decision == 'approved':
        if state['missing_prices'] and data.approved_amount is None:
            raise HTTPException(422, 'Prices are missing. Enter an explicit approved amount.')
        if amount < Decimal(state['estimated_cost']) or amount > Decimal(state['snapshot']['budget']):
            raise HTTPException(422, 'Approved amount must cover the estimate and stay within the party budget.')
    if review.status != 'submitted':
        if review.status == data.decision and review.note == data.note and (data.decision != 'approved' or review.approved_amount == amount):
            return state
        raise HTTPException(409, 'This version already has an owner decision. Submit a changed plan for a new review.')
    review.status, review.note, review.reviewed_by, review.reviewed_at = data.decision, data.note, user.id, now
    review.approved_amount = amount if data.decision == 'approved' else None
    db.flush()
    result = party_state(db, household_id, entry)
    db.commit()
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


@router.get('/spending')
def spending(household_id: int, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    house = db.get(Household, household_id)
    start, end = week_bounds(house, now)
    return {'currency': 'INR', 'per_order_limit': money(house.per_order_limit), 'weekly_limit': money(house.weekly_limit),
            'unpriced_legacy_lines': unpriced_history(db, household_id),
            'committed_this_week': money(committed_week(db, house, now)), 'week_start': start, 'week_end': end}


@router.put('/spending')
def save_limits(household_id: int, data: LimitsInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, edit=True)
    house = lock_household(db, household_id)
    house.per_order_limit, house.weekly_limit = data.per_order_limit, data.weekly_limit
    db.commit()
    return {'per_order_limit': money(house.per_order_limit), 'weekly_limit': money(house.weekly_limit), 'currency': 'INR'}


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
    reasons, blockers = purchase_reasons(db, household, row, now) if not row.committed_at else ([], [])
    return {'id': row.id, 'version': digest(row.payload), 'payload': row.payload, 'amount': money(row.amount), 'currency': 'INR',
            'proposed_amount': money(row.amount), 'approved_amount': money(row.amount) if row.approved_at else None,
            'actual_cost': money(row.amount) if row.committed_at else None,
            'status': row.status, 'approved_at': row.approved_at, 'committed_at': row.committed_at,
            'approval_required': reasons if row.approved_at is None else [], 'blocking_reasons': blockers,
            'lines': [order_view(line) for line in db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.purchase_id == row.id).order_by(ExternalOrderLine.id))]}


@router.get('/purchases')
def list_purchases(household_id: int, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    house = db.get(Household, household_id)
    return [purchase_view(db, house, row, now) for row in db.scalars(select(Purchase).where(Purchase.household_id == household_id).order_by(Purchase.id.desc()))]


@router.post('/purchases', status_code=201)
def propose_purchase(household_id: int, data: PurchaseInput, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db)
    house = lock_household(db, household_id)
    payload = data.model_dump(mode='json')
    existing = db.scalar(select(Purchase).where(Purchase.household_id == household_id, Purchase.client_key == str(data.client_key)))
    if existing:
        if existing.payload != payload:
            raise HTTPException(409, 'This action key already belongs to a different purchase.')
        return purchase_view(db, house, existing, now)
    version = None
    if data.meal_id:
        entry = find_meal(db, household_id, meal_id=data.meal_id)
        if not entry.is_party:
            raise HTTPException(422, 'Select a party meal, or record a routine purchase.')
        version = party_state(db, household_id, entry)['version']
    amount = sum((line.actual_cost for line in data.lines), Decimal(0))
    if amount > Decimal('99999999999.99'):
        raise HTTPException(422, 'Total order cost is too large.')
    row = Purchase(household_id=household_id, client_key=str(data.client_key), payload=payload, amount=amount,
                   meal_id=data.meal_id, party_version=version, status='proposed', created_at=now)
    db.add(row)
    db.flush()
    result = purchase_view(db, house, row, now)
    db.commit()
    return result


def find_purchase(db, household_id, purchase_id):
    row = db.scalar(select(Purchase).where(Purchase.household_id == household_id, Purchase.id == purchase_id))
    if row is None:
        raise HTTPException(404, 'Purchase not found.')
    return row


@router.post('/purchases/{purchase_id}/approve')
def approve_purchase(household_id: int, purchase_id: int, data: PurchaseApproval, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, edit=True)
    house = lock_household(db, household_id)
    row = find_purchase(db, household_id, purchase_id)
    if digest(row.payload) != data.version:
        raise HTTPException(409, 'Purchase changed. Refresh before approving.')
    _, blockers = purchase_reasons(db, house, row, now)
    if blockers:
        raise HTTPException(409, ' '.join(blockers))
    if not row.committed_at and row.approved_at is None:
        row.approved_by, row.approved_at = user.id, now
    db.flush()
    result = purchase_view(db, house, row, now)
    db.commit()
    return result


@router.post('/purchases/{purchase_id}/record')
def record_purchase(household_id: int, purchase_id: int, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db)
    house = lock_household(db, household_id)
    row = find_purchase(db, household_id, purchase_id)
    if row.committed_at:
        return purchase_view(db, house, row, now)
    reasons, blockers = purchase_reasons(db, house, row, now)
    if blockers or (reasons and row.approved_at is None):
        raise HTTPException(409, 'Owner approval required: ' + '; '.join(blockers + reasons))
    for index, line in enumerate(row.payload['lines']):
        key, unit, quantity = canonical(line['ingredient'], line['unit'], Decimal(line['quantity']))
        arrival = datetime.fromisoformat(line['expected_arrival']) if line['expected_arrival'] else None
        db.add(ExternalOrderLine(household_id=household_id, client_key=str(uuid5(NAMESPACE_URL, f'purchase:{row.id}:{index}')),
                                purchase_id=row.id, ingredient_key=key, unit=unit, ordered_quantity=quantity,
                                outstanding_quantity=quantity, actual_cost=Decimal(line['actual_cost']),
                                expected_arrival=local_arrival(arrival, house), status='outstanding'))
    row.status, row.committed_at = 'recorded', now
    db.flush()
    result = purchase_view(db, house, row, now)
    db.commit()
    return result


@router.post('/orders/{order_id}/receipts')
def receive(household_id: int, order_id: int, data: ReceiptInput, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    result = write_receipt(db, household_id, order_id, data, user, now)
    db.commit()
    return result


def write_receipt(db, household_id, order_id, data, user, now):
    require_household(household_id, user, db)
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


@router.get('/meals/{meal_date}/{slot}/completion')
def completion_preview(household_id: int, meal_date: date, slot: Slot, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db)
    entry = find_meal(db, household_id, meal_date, slot)
    meal = meal_view(db, household_id, entry)
    saved = db.get(MealCompletion, entry.id)
    return {'version': digest(meal_snapshot(meal)), 'usage': saved.usage if saved else usage_for(meal), 'completed_at': entry.completed_at}


@router.post('/meals/{meal_date}/{slot}/complete')
def complete_meal(household_id: int, meal_date: date, slot: Slot, data: CompletionInput, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db)
    lock_household(db, household_id)
    entry = find_meal(db, household_id, meal_date, slot)
    payload = data.model_dump(mode='json')
    prior = db.scalar(select(MealCompletion).where(MealCompletion.household_id == household_id, MealCompletion.client_key == str(data.client_key)))
    if prior and (prior.meal_id != entry.id or prior.payload != payload):
        raise HTTPException(409, 'This completion action key already belongs to another action.')
    saved = db.get(MealCompletion, entry.id)
    if saved:
        return {'completed_at': saved.completed_at, 'usage': saved.usage}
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
    if shortages:
        raise HTTPException(422, 'Insufficient confirmed stock. Correct pantry checks or actual usage: ' + '; '.join(shortages))
    for pantry, quantity in balances:
        if quantity:
            pantry.quantity -= quantity
    entry.completed_at = now
    db.add(MealCompletion(meal_id=entry.id, household_id=household_id, client_key=str(data.client_key), usage=usage, payload=payload, completed_at=now))
    db.commit()
    return {'completed_at': now, 'usage': usage}
