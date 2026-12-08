"""Party approvals, purchases, partial receipts and meal completion endpoints."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_cook, require_household
from app.core.clock import current_time
from app.core.quantities import decimal_text
from app.core.schemas import Slot
from app.db.session import get_db
from app.features.groceries.models import ExternalOrderLine, Purchase
from app.features.groceries.purchasing_schemas import (
    CompletionInput,
    LimitsInput,
    PartyInput,
    PurchaseApproval,
    PurchaseInput,
    ReceiptInput,
    ReviewInput,
)
from app.features.groceries.purchasing_service import (
    committed_week,
    digest,
    find_meal,
    find_purchase,
    local_arrival,
    lock_household,
    meal_snapshot,
    meal_view,
    money,
    party_state,
    purchase_reasons,
    purchase_view,
    unpriced_history,
    usage_for,
    week_bounds,
    write_party_plan,
    write_receipt,
)
from app.features.groceries.service import grocery_plan
from app.features.households.models import Household, User
from app.features.meal_planning.models import MealCompletion, PartyPlan, PartyReview
from app.features.pantry.models import PantryBalance
from app.features.pantry.units import canonical


router = APIRouter(prefix='/api/households/{household_id}', tags=['Purchases and completion'])


@router.get('/meals/{meal_date}/{slot}/party')
def read_party(household_id: int, meal_date: date, slot: Slot, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='party.read')
    entry = find_meal(db, household_id, meal_date, slot)
    state = party_state(db, household_id, entry)
    start = meal_date - timedelta(days=1) if meal_date > date.min else meal_date
    groceries = grocery_plan(db, household_id, start, meal_date, focus=(meal_date, slot))
    from app.features.groceries.calculation import for_meal
    return state | {'additional_groceries': for_meal(groceries, meal_date, slot)}


@router.put('/meals/{meal_date}/{slot}/party')
def edit_party(household_id: int, meal_date: date, slot: Slot, data: PartyInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    result = write_party_plan(db, household_id, meal_date, slot, data, user)
    db.commit()
    return result


@router.post('/meals/{meal_date}/{slot}/party/submit')
def submit_party(household_id: int, meal_date: date, slot: Slot, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db, action='party.submit')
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
    require_household(household_id, user, db, action='party.approve')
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


@router.get('/spending')
def spending(household_id: int, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='spending.read')
    house = db.get(Household, household_id)
    start, end = week_bounds(house, now)
    return {'currency': 'INR', 'per_order_limit': money(house.per_order_limit), 'weekly_limit': money(house.weekly_limit),
            'unpriced_legacy_lines': unpriced_history(db, household_id),
            'committed_this_week': money(committed_week(db, house, now)), 'week_start': start, 'week_end': end}


@router.put('/spending')
def save_limits(household_id: int, data: LimitsInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='spending.write')
    house = lock_household(db, household_id)
    house.per_order_limit, house.weekly_limit = data.per_order_limit, data.weekly_limit
    db.commit()
    return {'per_order_limit': money(house.per_order_limit), 'weekly_limit': money(house.weekly_limit), 'currency': 'INR'}


@router.get('/purchases')
def list_purchases(household_id: int, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='purchases.read')
    house = db.get(Household, household_id)
    return [purchase_view(db, house, row, now) for row in db.scalars(select(Purchase).where(Purchase.household_id == household_id).order_by(Purchase.id.desc()))]


@router.post('/purchases', status_code=201)
def propose_purchase(household_id: int, data: PurchaseInput, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db, action='purchases.write')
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


@router.post('/purchases/{purchase_id}/approve')
def approve_purchase(household_id: int, purchase_id: int, data: PurchaseApproval, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='purchases.approve')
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
    require_cook(household_id, user, db, action='purchases.record')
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


@router.get('/meals/{meal_date}/{slot}/completion')
def completion_preview(household_id: int, meal_date: date, slot: Slot, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_household(household_id, user, db, action='meals.read')
    entry = find_meal(db, household_id, meal_date, slot)
    meal = meal_view(db, household_id, entry)
    saved = db.scalar(select(MealCompletion).where(MealCompletion.meal_id == entry.id, MealCompletion.household_id == household_id))
    return {'version': digest(meal_snapshot(meal)), 'usage': saved.usage if saved else usage_for(meal), 'completed_at': entry.completed_at}


@router.post('/meals/{meal_date}/{slot}/complete')
def complete_meal(household_id: int, meal_date: date, slot: Slot, data: CompletionInput, now: datetime = Depends(current_time), user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_cook(household_id, user, db, action='meals.complete')
    lock_household(db, household_id)
    entry = find_meal(db, household_id, meal_date, slot)
    payload = data.model_dump(mode='json')
    prior = db.scalar(select(MealCompletion).where(MealCompletion.household_id == household_id, MealCompletion.client_key == str(data.client_key)))
    if prior and (prior.meal_id != entry.id or prior.payload != payload):
        raise HTTPException(409, 'This completion action key already belongs to another action.')
    saved = db.scalar(select(MealCompletion).where(MealCompletion.meal_id == entry.id, MealCompletion.household_id == household_id))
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
