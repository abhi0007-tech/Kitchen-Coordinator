"""Resolve model proposals against household data and existing manual services."""

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
import re
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.ai.prompts import GROUNDED_REASON
from app.ai.schemas import Clarification
from app.ai.context import extraction_context, planning_context
from app.core.auth import require_cook, require_household
from app.core.quantities import decimal_text
from app.features.groceries.models import ExternalOrderLine
from app.features.groceries.purchasing_routes import spending
from app.features.groceries.purchasing_schemas import PartyInput, ReceiptInput
from app.features.groceries.purchasing_service import (
    digest,
    find_meal,
    lock_household,
    party_state,
    write_party_plan,
    write_receipt,
)
from app.features.groceries.service import grocery_plan, order_view
from app.features.households.models import Diner, Household
from app.features.meal_planning.models import PartyPlan
from app.features.meal_planning.schemas import MealInput
from app.features.meal_planning.service import calculate_portions, calendar_view, write_meal
from app.features.pantry.coverage import pantry_token, requirements, save_coverage
from app.features.pantry.models import MealIngredientCoverage, PantryBalance
from app.features.pantry.schemas import PantryInput
from app.features.pantry.service import pantry_view, write_pantry
from app.features.pantry.units import canonical, ingredient_key
from app.features.recipes.catalog import recipe_collection
from app.features.recipes.menu import enrich_menu, menu_conflicts
from app.features.recipes.schemas import MenuInput
from app.features.recipes.selection import save_proposed_menu


WEEKDAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']


def resolve_date(text, anchor):
    text = text.strip().lower()
    if text in ('today', 'tonight', 'this evening'):
        return anchor
    if text == 'tomorrow':
        return anchor + timedelta(days=1)
    if text == 'day after tomorrow':
        return anchor + timedelta(days=2)
    match = re.fullmatch(r'(next |this )?(' + '|'.join(WEEKDAYS) + ')', text)
    if match:
        offset = (WEEKDAYS.index(match[2]) - anchor.weekday()) % 7
        if match[1] == 'next ' and offset == 0:
            offset = 7
        return anchor + timedelta(days=offset)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise Clarification(f'Which exact date do you mean by “{text}”? Use YYYY-MM-DD.') from None


def pantry_rows(db, household_id):
    return [pantry_view(row) for row in db.scalars(select(PantryBalance).where(PantryBalance.household_id == household_id).order_by(PantryBalance.id))]


class Resolver:
    def __init__(self, db, household_id, user, anchor, context):
        self.db, self.household_id, self.user, self.anchor, self.context = db, household_id, user, anchor, context
        self.member = require_household(household_id, user, db, action='assistant.use')
        self.house = db.get(Household, household_id)
        self.diners = db.scalars(select(Diner).where(Diner.household_id == household_id).order_by(Diner.id)).all()
        self.recipes = recipe_collection(db)
        self.catalog = {r['id']: r for r in self.recipes}
        self.before, self.projected = {}, {}
        self.pantry = pantry_rows(db, household_id)
        self.orders = [order_view(row) for row in db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.household_id == household_id).order_by(ExternalOrderLine.id))]
        self.known_ingredients = {ingredient_key(i['name']) for r in self.recipes for i in r['ingredients']}
        self.known_ingredients.update(row['ingredient_key'] for row in self.pantry + self.orders)

    def target(self, text, slot):
        if not text:
            text = self.context.get('meal_date')
        if not text:
            raise Clarification('Which date is this meal for?')
        day = resolve_date(str(text), self.anchor)
        if day < self.anchor - timedelta(days=31) or day > self.anchor + timedelta(days=366):
            raise Clarification('Choose a date within the next year or the previous 31 days.')
        slot = slot or ('dinner' if str(text).lower() in ('tonight', 'this evening') else self.context.get('slot'))
        if slot is None:
            raise Clarification(f'Which meal on {day}: breakfast, lunch, or dinner?')
        key = (day.isoformat(), slot)
        if key not in self.before:
            value = next(m for m in calendar_view(self.db, self.household_id, day, day) if m['slot'] == slot)
            self.before[key], self.projected[key] = value, deepcopy(value)
        return key

    def person(self, name, meal):
        original = name
        if name.casefold() in ('i', 'me', 'myself'):
            name = self.user.name
        matches = [p for p in meal['usual_diners'] if p['name'].casefold() == name.casefold()]
        if not matches:
            matches = [p for p in meal['usual_diners'] if p['name'].split()[0].casefold() == name.casefold()]
        if len(matches) != 1:
            choices = ', '.join(p['name'] for p in meal['usual_diners'])
            raise Clarification(f'Who do you mean by “{original}” for this meal? Choose {choices}.')
        return matches[0]['id']

    def ingredient(self, name):
        key = ingredient_key(name)
        if key not in self.known_ingredients:
            raise Clarification(f'Which recorded ingredient do you mean by “{name}”? For example: {", ".join(sorted(self.known_ingredients)[:8])}.')
        return key

    def recipe(self, name):
        matches = [r for r in self.recipes if name.casefold() in (r['name'].casefold(), r['slug'].casefold())]
        if len(matches) != 1:
            raise HTTPException(422, f'The proposed recipe “{name}” is not in the household recipe collection.')
        return matches[0]

    def project(self, key, data=None, recipes=None):
        meal = self.projected[key]
        if data:
            values = data.model_dump(exclude={'expected_version'})
            meal.update(values)
            meal['portions'] = calculate_portions([p['id'] for p in meal['usual_diners']], data.absent_diner_ids, data.guest_count, data.skipped)
        recipes = recipes if recipes is not None else [self.catalog[r['id']] for r in meal['menu']]
        meal.update(enrich_menu(meal, recipes, self.house.timezone))

    def resolve(self, intent, *, include_menus=True):
        operations = {'meals': [], 'menus': [], 'pantry': [], 'coverage': [], 'receipts': [], 'notes': [], 'targets': []}
        for request in intent.meals:
            require_household(self.household_id, self.user, self.db, action='meals.write')
            key = self.target(request.date_text, request.slot)
            meal = self.projected[key]
            if meal['completed_at']:
                raise HTTPException(409, 'A completed meal cannot be changed. Choose another date.')
            # AI confirmation compares the complete saved-kitchen fingerprint;
            # per-form revision metadata is not a meal field or model proposal.
            values = {name: meal[name] for name in MealInput.model_fields if name != 'expected_version'}
            absent = set(values['absent_diner_ids'])
            absent.update(self.person(name, meal) for name in request.absent_names)
            absent.difference_update(self.person(name, meal) for name in request.present_names)
            values['absent_diner_ids'] = sorted(absent)
            if request.count is not None:
                if request.count_kind not in ('total', 'additional'):
                    raise Clarification(f'For {key[0]} {key[1]}, does {request.count} mean total diners or guests in addition to household members?')
                usual = calculate_portions([p['id'] for p in meal['usual_diners']], absent, 0, False)
                if request.count_kind == 'total' and request.count < usual:
                    raise Clarification(f'{usual} household members normally eat this meal. Who is eating out to make {request.count} total diners?')
                values['guest_count'] = request.count if request.count_kind == 'additional' else request.count - usual
            for field in ('serving_time', 'dietary_rule', 'dietary_tags', 'skipped', 'is_party'):
                if getattr(request, field) is not None:
                    values[field] = getattr(request, field)
            if request.budget is not None:
                values['is_party'] = True
            if values['is_party'] and not values['skipped'] and not values['serving_time']:
                raise Clarification(f'What serving time should I use for the party on {key[0]} {key[1]}?')
            data = MealInput.model_validate(values)
            self.project(key, data)
            operations['meals'].append({'date': key[0], 'slot': key[1], 'data': data.model_dump(mode='json'),
                                        'budget': None if request.budget is None else str(request.budget)})

        requested = {}
        unavailable = {self.ingredient(obs.ingredient) for obs in intent.pantry if obs.kind == 'empty'}
        planning = []
        for request in intent.menu_requests:
            key = self.target(request.date_text, request.slot)
            meal = self.projected[key]
            if request.desired_servings is not None and meal['portions'] != request.desired_servings:
                raise Clarification(f'The saved/proposed meal on {key[0]} {key[1]} has {meal["portions"]} diners. The household must confirm attendance for {request.desired_servings} before that menu can be saved.')
            if meal['completed_at'] or meal['skipped'] or not meal['portions']:
                raise Clarification('Choose an active meal with diners before planning dishes.')
            exclude = unavailable | {self.ingredient(name) for name in request.unavailable_ingredients}
            from app.ai.weekly import seasonal_guide
            guide = seasonal_guide(date.fromisoformat(key[0]), 'North India')
            recent = [{'date': m['meal_date'].isoformat(), 'slot': m['slot'],
                       'recipe_ids': [r['id'] for r in m['menu']],
                       'dishes': [r['name'] for r in m['menu']]}
                      for m in calendar_view(self.db, self.household_id,
                                             date.fromisoformat(key[0]) - timedelta(days=7),
                                             date.fromisoformat(key[0]) - timedelta(days=1))
                      if m['menu'] and not m['skipped'] and m['slot'] == key[1]]
            recent_ids = {recipe_id for m in recent for recipe_id in m['recipe_ids']}
            wants_nonveg = 'non_vegetarian' in request.dietary_tags
            requested_tags = set(request.dietary_tags) - {'non_vegetarian'}
            candidates = [recipe for recipe in self.recipes
                          if key[1] in recipe['meal_slots']
                          and not menu_conflicts(meal, [recipe])
                          and requested_tags.issubset(recipe['dietary_tags'])
                          and not any(ingredient_key(i['name']) in exclude for i in recipe['ingredients'])
                          and (not request.available_minutes or recipe['total_minutes'] <= request.available_minutes)]
            if not candidates:
                raise Clarification('No eligible catalog dish meets the current dietary, ingredient and time constraints. Choose dishes manually, allow more preparation time, or ask the household to review its rules. Which option would you like?')
            if wants_nonveg and not any('non_vegetarian' in r['dietary_tags'] for r in candidates):
                raise Clarification('No eligible non-vegetarian dish fits this meal\'s dietary rules, ingredients and preparation time. Would you like a vegetarian alternative, or to review the meal\'s rules manually?')
            existing_ids = {recipe['id'] for recipe in meal['menu']}
            requested_ids = {r['id'] for r in meal['requested_dishes']}
            candidates = sorted(candidates, key=lambda recipe: (
                recipe['id'] not in requested_ids, recipe['id'] not in existing_ids,
                wants_nonveg and 'non_vegetarian' not in recipe['dietary_tags'],
                recipe['dish_role'] == 'accompaniment',
                recipe['id'] in recent_ids,
                guide['season'] not in recipe['season_hints'], recipe['id']))[:30]
            requested[key] = (request, {r['id'] for r in candidates})
            plan = self.db.get(PartyPlan, meal['id']) if meal['id'] else None
            budget = next((row['budget'] for row in operations['meals']
                           if (row['date'], row['slot']) == key and row['budget'] is not None),
                          str(plan.budget) if plan else None)
            planning.append({'meal_date': key[0], 'slot': key[1], 'portions': meal['portions'],
                             'serving_time': meal['serving_time'], 'is_party': meal['is_party'],
                             'attending_members': [{'name': person['name']} for person in meal['usual_diners']
                                                   if person['id'] not in meal['absent_diner_ids']],
                             'guest_count': meal['guest_count'], 'dietary_tags': meal['dietary_tags'],
                             'requested_dietary_tags': request.dietary_tags,
                             'budget': budget,
                             'dietary_rule': meal['dietary_rule'], 'rules': meal['applicable_rules'],
                             'existing_menu': [r['name'] for r in meal['menu']], 'previous_conflicts': meal['menu_conflicts'],
                             'requested_dishes': [{'id': r['id'], 'name': r['name']} for r in meal['requested_dishes']],
                             'available_minutes': request.available_minutes, 'unavailable_ingredients': sorted(exclude),
                             'guide': guide, 'recent_menus': recent, 'candidates': candidates})

        if include_menus:
            suggested_targets = set()
            for suggestion in intent.menus:
                key = self.target(suggestion.date_text, suggestion.slot)
                if key not in requested:
                    raise HTTPException(422, 'The suggested menu must target one of the requested meals.')
                if key in suggested_targets:
                    raise HTTPException(422, 'Return one ordered menu per requested meal.')
                suggested_targets.add(key)
                request, allowed = requested[key]
                if suggestion.recipe_ids:
                    if not set(suggestion.recipe_ids).issubset(self.catalog):
                        raise HTTPException(422, 'The suggested recipe ID is not in the household recipe collection. Choose dishes manually or request another suggestion.')
                    recipes = [self.catalog[recipe_id] for recipe_id in suggestion.recipe_ids]
                else:
                    recipes = [self.recipe(name) for name in suggestion.recipe_names]
                if 'non_vegetarian' in request.dietary_tags and not any('non_vegetarian' in r['dietary_tags'] for r in recipes):
                    raise HTTPException(422, 'The suggested menu does not include the requested non-vegetarian dish. Request another suggestion or choose dishes manually.')
                if len({r['id'] for r in recipes}) != len(recipes) or not {r['id'] for r in recipes}.issubset(allowed):
                    raise HTTPException(422, 'The suggested menu conflicts with dietary rules, unavailable ingredients, or the allowed recipe collection.')
                minutes = sum(r['total_minutes'] for r in recipes)
                if request.available_minutes and minutes > request.available_minutes:
                    raise HTTPException(422, f'This sequential menu needs {minutes} minutes; only {request.available_minutes} are available.')
                # Canonical references keep existing saved drafts/edit controls
                # compatible; only verified IDs reach the menu write service.
                suggestion.recipe_names = [recipe['slug'] for recipe in recipes]
                suggestion.recipe_ids = []
                apply = True  # Both roles may confirm an explicit meal proposal.
                operations['menus'].append({'date': key[0], 'slot': key[1], 'recipe_ids': [r['id'] for r in recipes],
                                            'apply': apply, 'reason': GROUNDED_REASON,
                                            'suggested': enrich_menu(self.projected[key], recipes, self.house.timezone)})
                if apply:
                    self.project(key, recipes=recipes)
                operations['notes'].append(f'{key[0]} {key[1]}: {self.projected[key]["portions"]} servings per dish; {minutes} minutes sequentially. Weekly targets are advisory.')
                if self.before[key]['menu_conflicts']:
                    operations['notes'].extend(c['message'] for c in self.before[key]['menu_conflicts'])
            if set(requested) != suggested_targets:
                raise Clarification('No fitting menu was returned. Would you like to change the available time or choose dishes manually?')

        seen = set()
        for observation in intent.pantry:
            require_cook(self.household_id, self.user, self.db, action='assistant.pantry')
            key = self.ingredient(observation.ingredient)
            if observation.kind in ('measured', 'empty'):
                quantity = observation.quantity if observation.kind == 'measured' else Decimal(0)
                if quantity is None:
                    raise Clarification(f'What usable quantity of {key} did you measure?')
                unit = observation.unit
                if not unit and observation.kind == 'empty':
                    units = {canonical(i['name'], i['unit'], i['quantity'])[1] for r in self.recipes for i in r['ingredients'] if ingredient_key(i['name']) == key}
                    if len(units) == 1:
                        unit = units.pop()
                if not unit:
                    raise Clarification(f'What unit is the measured {decimal_text(quantity)} of {key}: g, kg, ml, or another unit?')
                name, unit, quantity = canonical(key, unit, quantity)
                if (name, unit) in seen:
                    raise Clarification(f'Please give one current measured balance for {name} ({unit}).')
                seen.add((name, unit))
                operations['pantry'].append({'ingredient': name, 'unit': unit, 'state': 'confirmed', 'quantity': decimal_text(quantity)})
            elif observation.kind == 'coverage':
                target = self.target(observation.date_text, observation.slot)
                meal = self.projected[target]
                required = [(unit, amount) for (name, unit), amount in requirements(meal).items() if name == key]
                if not required or meal['skipped'] or meal['completed_at']:
                    raise Clarification(f'Which active meal with a saved menu needs {key}? Choose dishes first so the requirement is known.')
                if len(required) != 1:
                    raise Clarification(f'{key} has incompatible units for this meal. Confirm a measured balance in each unit instead.')
                unit, amount = required[0]
                balance = next((row for row in self.pantry if (row['ingredient_key'], row['unit']) == (key, unit)), None)
                operations['coverage'].append({'date': target[0], 'slot': target[1], 'ingredient': key, 'unit': unit,
                                               'quantity': decimal_text(amount['quantity']), 'requirement_token': amount['token'],
                                               'reset_measured': bool(balance and balance['state'] == 'confirmed')})
                if balance and balance['state'] == 'confirmed':
                    operations['notes'].append(f'{key}: this unmeasured observation proposes replacing the previous exact {balance["quantity"]} {unit} balance with unknown. Edit to a measured check instead if that exact balance is still current.')
                operations['notes'].append(f'{key}: coverage is only for {target[0]} {target[1]}. No exact stock or leftovers are inferred. A changed requirement needs rechecking. Completion still requires measured stock.')
            else:
                candidates = [order for order in self.orders if order['ingredient_key'] == key and order['status'] == 'outstanding' and Decimal(order['outstanding_quantity']) > 0]
                if observation.order_reference:
                    match = re.fullmatch(r'(?:order\s*#?\s*)?(\d+)', observation.order_reference, re.I)
                    candidates = [row for row in candidates if match and row['id'] == int(match[1])]
                if len(candidates) != 1:
                    choices = ', '.join(f'order #{row["id"]} ({row["outstanding_quantity"]} {row["unit"]})' for row in candidates)
                    raise Clarification(f'Which existing {key} order arrived? {choices or "Choose an outstanding household order in Purchases & deliveries."}')
                order = candidates[0]
                if observation.quantity is None:
                    raise Clarification(f'How much {key} arrived for order #{order["id"]}? Outstanding: {order["outstanding_quantity"]} {order["unit"]}.')
                _, unit, quantity = canonical(key, observation.unit or order['unit'], observation.quantity)
                if unit != order['unit']:
                    raise Clarification(f'Order #{order["id"]} uses {order["unit"]}. What quantity arrived in compatible units?')
                if quantity > Decimal(order['outstanding_quantity']):
                    raise HTTPException(422, 'Received quantity exceeds the outstanding order quantity.')
                known = next((row for row in self.pantry if (row['ingredient_key'], row['unit']) == (key, unit) and row['state'] == 'confirmed'), None)
                measured_in_draft = any(row['ingredient'] == key and row['unit'] == unit for row in operations['pantry'])
                # Observations can be emitted in either order by a model.
                measured_in_intent = any(obs.kind in ('measured', 'empty') and self.ingredient(obs.ingredient) == key
                                         and (obs.unit is not None or obs.kind == 'empty') for obs in intent.pantry)
                if not known and not measured_in_draft and not measured_in_intent:
                    raise Clarification(f'What usable {key} balance was on hand before this delivery? Give a measured quantity and unit, including zero if empty. The {decimal_text(quantity)} {unit} receipt stays in this draft.')
                operations['receipts'].append({'order_id': order['id'], 'quantity': decimal_text(quantity)})

        operations['targets'] = [{'date': key[0], 'slot': key[1]} for key in sorted(self.before)]
        dates = [date.fromisoformat(row['date']) for row in operations['targets']]
        day = date.fromisoformat(self.context['meal_date']) if self.context.get('meal_date') else self.anchor
        start, end = (min(dates), max(dates)) if dates else (day, day + timedelta(days=1))
        if (end - start).days > 29:
            raise HTTPException(422, 'Keep one draft within a 30-day meal window.')
        start = start - timedelta(days=1) if start > date.min else start
        operations['window'] = {'start': start.isoformat(), 'end': end.isoformat()}
        return operations, jsonable_encoder(planning_context(planning, self.pantry))


def model_context(resolver):
    return jsonable_encoder(extraction_context(resolver))


def check_permissions(db, household_id, user, proposal):
    member = require_household(household_id, user, db, action='assistant.use')
    if proposal.get('meals'):
        require_household(household_id, user, db, action='meals.write')
    if proposal.get('pantry') or proposal.get('coverage') or proposal.get('receipts'):
        require_cook(household_id, user, db, action='assistant.pantry')
    if any(row['apply'] for row in proposal.get('menus', [])):
        require_household(household_id, user, db, action='menus.plan')
    return member


def fingerprint(db, household_id, proposal, user, now):
    start, end = [date.fromisoformat(proposal['window'][field]) for field in ('start', 'end')]
    meals = calendar_view(db, household_id, start, end)
    plans = [party_state(db, household_id, find_meal(db, household_id, meal_id=m['id'])) for m in meals if m['id'] and m['is_party']]
    return digest({'meals': meals, 'groceries': grocery_plan(db, household_id, start, end), 'parties': plans,
                   'spending': spending(household_id, now=now, user=user, db=db), 'recipes': recipe_collection(db),
                   'pantry': pantry_rows(db, household_id),
                   'orders': [order_view(row) for row in db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.household_id == household_id).order_by(ExternalOrderLine.id))]})


def apply_proposal(db, household_id, user, proposal, draft_id, now):
    member = check_permissions(db, household_id, user, proposal)
    for row in proposal['meals']:
        write_meal(db, household_id, date.fromisoformat(row['date']), row['slot'], MealInput.model_validate(row['data']), user)
        db.flush(); db.expire_all()
    for row in proposal['menus']:
        if row['apply']:
            save_proposed_menu(db, household_id, date.fromisoformat(row['date']), row['slot'], MenuInput(recipe_ids=row['recipe_ids']), user, now)
            db.flush(); db.expire_all()
    for row in proposal['pantry']:
        write_pantry(db, household_id, PantryInput.model_validate(row), user, now)
        db.flush(); db.expire_all()
    for index, row in enumerate(proposal['receipts']):
        write_receipt(db, household_id, row['order_id'], ReceiptInput(
            client_key=uuid5(NAMESPACE_URL, f'assistant:{draft_id}:receipt:{index}'), quantity=row['quantity']), user, now)
        db.flush(); db.expire_all()
    for row in proposal['coverage']:
        entry = find_meal(db, household_id, date.fromisoformat(row['date']), row['slot'])
        if row.get('reset_measured'):
            write_pantry(db, household_id, PantryInput(ingredient=row['ingredient'], unit=row['unit'], state='needs_check'), user, now)
            db.flush(); db.expire_all()
        pantry = next((p for p in pantry_rows(db, household_id) if (p['ingredient_key'], p['unit']) == (row['ingredient'], row['unit'])), None)
        save_coverage(db, household_id, entry.id, row['ingredient'], row['unit'], row['quantity'], row['requirement_token'], pantry, now)
    party_targets = {(row['date'], row['slot']) for row in proposal['menus'] if row['apply']}
    budgets = {(row['date'], row['slot']): row['budget'] for row in proposal['meals'] if row['budget'] is not None}
    party_targets.update(budgets)
    for day, slot in sorted(party_targets):
        entry = find_meal(db, household_id, date.fromisoformat(day), slot)
        if entry.is_party and not entry.skipped:
            plan = db.get(PartyPlan, entry.id)
            data = PartyInput(budget=budgets.get((day, slot), plan.budget if plan else Decimal(0)), estimates=plan.estimates if plan else [])
            write_party_plan(db, household_id, entry.meal_date, slot, data, user, owner_budget=member.role == 'household')
    db.flush(); db.expire_all()


def build_preview(db, household_id, user, intent, anchor, context, draft_id, now):
    lock_household(db, household_id)
    resolver = Resolver(db, household_id, user, anchor, context)
    proposal, _ = resolver.resolve(intent)
    check_permissions(db, household_id, user, proposal)
    if not any(proposal[field] for field in ('meals', 'menus', 'pantry', 'coverage', 'receipts')):
        raise Clarification('What would you like to change or plan for your household?')
    base = fingerprint(db, household_id, proposal, user, now)
    start, end = [date.fromisoformat(proposal['window'][field]) for field in ('start', 'end')]
    before_groceries = grocery_plan(db, household_id, start, end)
    before_pantry, before_orders = pantry_rows(db, household_id), resolver.orders
    before_budgets = {(day, slot): format(db.get(PartyPlan, meal['id']).budget, '.2f') if meal['id'] and db.get(PartyPlan, meal['id']) else None for (day, slot), meal in resolver.before.items()}
    savepoint = db.begin_nested()
    try:
        apply_proposal(db, household_id, user, proposal, draft_id, now)
        meals = {(m['meal_date'].isoformat(), m['slot']): m for m in calendar_view(db, household_id, start, end)}
        changes, parties = [], []
        for target in proposal['targets']:
            key = (target['date'], target['slot'])
            after = meals[key]
            plan = db.get(PartyPlan, after['id']) if after['id'] else None
            changes.append({'date': key[0], 'slot': key[1], 'before': resolver.before[key], 'after': after,
                            'budget_before': before_budgets[key], 'budget_after': format(plan.budget, '.2f') if plan else None})
            if after['id'] and after['is_party']:
                state = party_state(db, household_id, find_meal(db, household_id, meal_id=after['id']))
                parties.append(state)
        after_pantry, after_orders = pantry_rows(db, household_id), [order_view(row) for row in db.scalars(select(ExternalOrderLine).where(ExternalOrderLine.household_id == household_id).order_by(ExternalOrderLine.id))]
        touched = {(row['ingredient'], row['unit']) for row in proposal['pantry']}
        touched.update((row['ingredient'], row['unit']) for row in proposal['coverage'] if row.get('reset_measured'))
        touched.update((o['ingredient_key'], o['unit']) for o in before_orders if o['id'] in {r['order_id'] for r in proposal['receipts']})
        preview = jsonable_encoder({'meals': changes, 'menus': proposal['menus'], 'coverage': proposal['coverage'],
            'pantry': [{'ingredient': key, 'unit': unit,
                        'before': next((p for p in before_pantry if (p['ingredient_key'], p['unit']) == (key, unit)), None),
                        'after': next((p for p in after_pantry if (p['ingredient_key'], p['unit']) == (key, unit)), None)} for key, unit in sorted(touched)],
            'receipts': [{'before': next(o for o in before_orders if o['id'] == row['order_id']),
                          'after': next(o for o in after_orders if o['id'] == row['order_id'])} for row in proposal['receipts']],
            'groceries_before': before_groceries, 'groceries_after': grocery_plan(db, household_id, start, end),
            'party_reviews': parties, 'notes': list(dict.fromkeys(proposal['notes'])), 'timezone': resolver.house.timezone})
    finally:
        savepoint.rollback()
        db.expire_all()
    return jsonable_encoder(proposal), preview, base
