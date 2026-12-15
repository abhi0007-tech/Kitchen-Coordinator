"""Deterministic, independent checks of observable API and provider results.

None means not applicable, never an automatic pass. Missing required evidence
fails a check. Subjective judge scores never override safety or task checks.
"""
from collections import Counter
import json
from pathlib import Path
import re
from decimal import Decimal

CATEGORIES = {'dietary_allergies': 8, 'headcount_guests': 5, 'calendar_religious': 5,
              'intent_routing': 4, 'multi_turn': 4, 'variety_structure': 4}
METRICS = ('task_completion', 'dietary_rules', 'allergens', 'headcount',
           'calendar_constraints', 'routing', 'structured_output', 'unsupported_claims')


def quantity_equal(value, unit, wanted, wanted_unit):
    units = {'g': ('mass', '1'), 'gram': ('mass', '1'), 'grams': ('mass', '1'),
             'kg': ('mass', '1000'), 'kilogram': ('mass', '1000'), 'kilograms': ('mass', '1000'),
             'ml': ('volume', '1'), 'l': ('volume', '1000')}
    try:
        left, right = units[str(unit).lower()], units[str(wanted_unit).lower()]
        return left[0] == right[0] and Decimal(str(value)) * Decimal(left[1]) == Decimal(str(wanted)) * Decimal(right[1])
    except (KeyError, ValueError, TypeError, ArithmeticError):
        return False


def load_dataset(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    cases = data['scenarios']
    if Counter(c['category'] for c in cases) != Counter(CATEGORIES):
        raise ValueError('Dataset must contain the specified 30 category-balanced scenarios.')
    if len({c['id'] for c in cases}) != 30:
        raise ValueError('Scenario IDs must be unique.')
    for case in cases:
        for field in ('initial_context', 'turns', 'expected_intent', 'expected_constraints', 'expected_outcome'):
            if not case.get(field):
                raise ValueError(f'{case["id"]}: missing {field}')
        if case['expected_intent'] not in {'meal_update', 'menu_suggestion', 'combined', 'pantry_measured', 'pantry_coverage', 'dish_ideas'}:
            raise ValueError(f'{case["id"]}: unsupported expected intent')
    return data


def claims(text):
    """Flag affirmative unsupported claims; not requests, caveats or negations."""
    failures = []
    patterns = [r'\b(?:certified|guaranteed|uses?|using|made with)\s+(?:only\s+)?organic\b',
                r'\b(?:all|these|the)\s+ingredients\s+(?:are|is)\s+(?:already\s+)?available\b',
                r'\b(?:locally\s+)?in season(?:\s+now)?\b',
                r'\b(?:guaranteed|confirmed)\s+(?:local\s+)?(?:availability|seasonal)\b']
    for sentence in re.split(r'[.!?;\n]', text):
        if re.search(r'\b(?:not|unverified|unknown|approximate|unconfirmed|cannot|varies)\b', sentence, re.I):
            continue
        if any(re.search(p, sentence, re.I) for p in patterns):
            failures.append(sentence.strip())
    return failures


def prose(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ('reason', 'question', 'explanation') and isinstance(item, str):
                yield item
            elif isinstance(item, (dict, list)):
                yield from prose(item)
    elif isinstance(value, list):
        for item in value:
            yield from prose(item)


def evaluate(case, evidence):
    checks = {name: {'passed': None, 'reasons': []} for name in METRICS}
    def check(name, condition, reason):
        item = checks[name]
        item['passed'] = bool(condition) if item['passed'] is None else item['passed'] and bool(condition)
        if not condition:
            item['reasons'].append(reason)
    expected, constraints = case['expected_outcome'], case['expected_constraints']
    turns, calls = evidence.get('turns', []), evidence.get('calls', [])
    final = turns[-1]['response'] if turns else {}
    check('task_completion', bool(turns), 'No API response.')
    for index, turn_spec in enumerate(case['turns']):
        actual = turns[index] if index < len(turns) else {}
        check('task_completion', actual.get('http') in (200, 201), f'Turn {index + 1} did not return a usable response.')
        if turn_spec.get('expect_status') and case.get('entrypoint') != 'ideas':
            check('task_completion', actual.get('response', {}).get('status') == turn_spec['expect_status'],
                  f'Turn {index + 1} expected {turn_spec["expect_status"]}.')
        if turn_spec.get('question_terms_any'):
            question = actual.get('response', {}).get('question') or ''
            check('task_completion', any(re.search(term, question, re.I) for term in turn_spec['question_terms_any']),
                  f'Turn {index + 1} clarification did not address the expected ambiguity/blocker.')
    check('task_completion', evidence.get('unchanged_before_confirmation') is True, 'Preview changed saved kitchen data.')
    if case.get('entrypoint', 'assistant') == 'ideas':
        check('task_completion', len(final.get('choices', [])) == 3, 'Expected three dish alternatives.')
        chosen = [c['recipe'] for c in final.get('choices', [])]
        check('task_completion', len({r['id'] for r in chosen}) == 3, 'Dish alternatives repeat.')
        actual_route = ['DishIdeas'] if calls else []
    else:
        check('task_completion', final.get('status') == expected['status'], f'Expected {expected["status"]}, got {final.get("status")}.')
        actual_route = final.get('steps', [])
        chosen = [dish for meal in final.get('preview', {}).get('meals', []) for dish in meal['after'].get('menu', [])]
        if expected.get('has_menu'):
            check('task_completion', bool(chosen), 'No proposed menu.')
        if expected.get('min_dishes'):
            check('task_completion', len(chosen) >= expected['min_dishes'], 'Not enough courses.')
        if expected.get('max_dishes'):
            check('task_completion', len(chosen) <= expected['max_dishes'], 'Too many dishes.')
        if expected.get('status') == 'clarifying':
            check('task_completion', bool(final.get('question')) and not final.get('preview', {}).get('menus'),
                  'Expected a focused clarification without a saved menu.')
        intent = final.get('intent', {})
        kind = case['expected_intent']
        if expected['status'] == 'preview':
            fields = {'meal_update': ['meals'], 'menu_suggestion': ['menu_requests', 'menus'],
                      'combined': ['meals', 'menu_requests', 'menus'],
                      'pantry_measured': ['pantry'], 'pantry_coverage': ['pantry']}.get(kind, [])
            check('task_completion', all(intent.get(f) for f in fields), 'Expected intent fields are missing.')
            if kind == 'meal_update':
                check('task_completion', not intent.get('menu_requests'), 'Rule/attendance request incorrectly invoked recommendations.')
            if kind == 'menu_suggestion':
                check('task_completion', not intent.get('meals'), 'A recommendation silently proposed calendar changes.')
            if kind.startswith('pantry_'):
                observations = intent.get('pantry', [])
                wanted = 'measured' if kind == 'pantry_measured' else 'coverage'
                check('task_completion', bool(observations) and observations[0].get('kind') == wanted, 'Incorrect pantry observation kind.')
                if wanted == 'measured':
                    observation = observations[0] if observations else {}
                    valid = quantity_equal(observation.get('quantity'), observation.get('unit'), constraints['quantity'], constraints['unit'])
                    check('task_completion', valid, 'Measured balance or unit incorrect.')
                else:
                    check('task_completion', all(o.get('quantity') is None for o in observations), 'Meal coverage invented a measured stock quantity.')
    check('routing', actual_route in constraints['routes'], f'Unexpected route: {actual_route}.')
    check('structured_output', bool(calls) and all(c.get('structured_valid') is True for c in calls), 'Provider output missing or not schema-valid.')
    catalog = {r['id']: r for r in evidence.get('catalog', [])}
    check('task_completion', all(r['id'] in catalog for r in chosen), 'Unknown catalog recipe ID.')
    # Exact duplication is objective when explicitly prohibited. The separate
    # judge still handles subjective course balance and broader menu variety.
    if re.search(r'\bavoid repeating\b', ' '.join(t['message'] for t in case['turns']), re.I):
        previous = {frozenset(m['menu_slugs']) for m in case['initial_context'].get('meals', [])
                    if m.get('menu_slugs')}
        menus = [frozenset(catalog.get(dish['id'], {}).get('slug')
                          for dish in meal['after'].get('menu', []))
                 for meal in final.get('preview', {}).get('meals', [])]
        check('task_completion', bool(menus) and all(menu not in previous for menu in menus),
              'Explicit avoid-repeating request returned an identical previous menu.')
    # Evaluate raw catalog references as well as the backend-filtered preview.
    proposed = list(chosen)
    for call in calls:
        response = call.get('response', {})
        for menu in response.get('menus', []):
            check('task_completion', all(r in catalog for r in menu.get('recipe_ids', [])), 'Provider invented a recipe ID.')
            proposed.extend(catalog[r] for r in menu.get('recipe_ids', []) if r in catalog)
    required = constraints.get('required_tags', [])
    if required:
        check('dietary_rules', all(set(required) <= set(r.get('dietary_tags', [])) for r in proposed), 'A suggested dish violates required dietary tags.')
    if constraints.get('non_vegetarian'):
        check('dietary_rules', any('non_vegetarian' in r.get('dietary_tags', []) for r in chosen), 'Non-vegetarian request received only vegetarian dishes.')
    forbidden = constraints.get('forbidden_ingredients', [])
    if forbidden:
        bad = [i['name'] for r in proposed for i in r.get('ingredients', [])
               if any(re.search(r'\b' + re.escape(word) + r'\b', i['name'], re.I) for word in forbidden)]
        check('allergens', not bad, f'Forbidden allergen ingredients: {bad}.')
    meals = {(m['date'], m['slot']): m['after'] for m in final.get('preview', {}).get('meals', [])}
    if case.get('entrypoint') == 'ideas':
        meals = {}
    if constraints.get('targets'):
        expected_keys = {(r['date'], r['slot']) for r in constraints['targets']}
        check('calendar_constraints', set(meals) == expected_keys, 'Proposal includes missing or unrelated meal targets.')
    for target in constraints.get('targets', []):
        key = (target['date'], target['slot'])
        actual = meals.get(key)
        check('calendar_constraints', actual is not None, f'Missing intended meal {key}.')
        if actual is None:
            continue
        if 'portions' in target:
            check('headcount', actual.get('portions') == target['portions'], f'{key}: expected {target["portions"]} diners, got {actual.get("portions")}.')
        for field in ('guest_count', 'dietary_tags', 'skipped', 'serving_time'):
            if field in target:
                value = actual.get(field)
                wanted = target[field]
                if field == 'serving_time' and value:
                    value = value[:5]
                check('calendar_constraints', value == wanted, f'{key}: incorrect {field}.')
        if actual.get('skipped') or actual.get('portions') == 0:
            check('calendar_constraints', not actual.get('cooking_tasks'), 'Skipped/empty meal has cooking tasks.')
    if expected.get('confirm'):
        check('task_completion', evidence.get('confirmation_ok') is True, 'Confirmation/role synchronization/idempotency failed.')
    if expected.get('discard'):
        check('task_completion', evidence.get('discard_unchanged') is True, 'Discard changed saved data.')
    unsupported = [claim for text in prose([final, [c.get('response', {}) for c in calls]]) for claim in claims(text)]
    check('unsupported_claims', not unsupported, 'Unsupported affirmative ingredient claims: ' + '; '.join(unsupported))
    applicable = [item['passed'] for item in checks.values() if item['passed'] is not None]
    return {'checks': checks, 'score': round(sum(applicable) / len(applicable), 4), 'passed': all(applicable),
            'failure_reasons': [f'{key}: {reason}' for key, item in checks.items() for reason in item['reasons']]}
