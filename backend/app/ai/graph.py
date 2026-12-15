"""One bounded LangGraph with conditional routing and no mutation tools."""

from datetime import date
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.ai.prompts import GROUNDED_REASON, HOUSEHOLD, PANTRY, PLANNING
from app.ai.schemas import AssistantIntent, Clarification, Extraction, MealRequest, MenuOutput


def dietary_directive(value, message, context):
    """Disambiguate a narrow rule-only command before routing to planning.

    Complex requests and questions remain structured-model extraction; this
    guard never treats a recommendation as permission to change a meal rule.
    """
    match = re.fullmatch(
        r'\s*(?:please\s+)?(?:make|keep|set)\s+'
        r'(?P<day>today|tomorrow|(?:next\s+)?(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)|\d{4}-\d{2}-\d{2})\s+'
        r'(?P<slot>breakfast|lunch|dinner)\s+(?:to\s+)?(?P<diet>vegan|vegetarian|gluten[- ]free|dairy[- ]free)(?:\s+only)?[.!]?\s*',
        message, re.I)
    if not match or context['role'] != 'household':
        return value
    tag = re.sub(r'[- ]', '_', match['diet'].lower())
    return Extraction(meals=[MealRequest(date_text=match['day'], slot=match['slot'].lower(),
                                        dietary_rule=f'{tag.replace("_", " ").capitalize()} only',
                                        dietary_tags=[tag])])


class State(TypedDict, total=False):
    intent: dict
    steps: list[str]
    question: str | None


def merge(previous, extracted, context, *, replace_single_target=False):
    from app.ai.proposals import resolve_date
    from app.features.pantry.units import ingredient_key
    def identity(row, keys):
        values = []
        for key in keys:
            value = row.get(key)
            if key == 'date_text' and value:
                try:
                    value = resolve_date(value, date.fromisoformat(context['today'])).isoformat()
                except Clarification:
                    pass
            if key == 'slot':
                value = value or context.get('slot')
            if key == 'ingredient' and value:
                value = ingredient_key(value)
            values.append(str(value).casefold())
        return tuple(values)
    result = AssistantIntent.model_validate(previous or {}).model_dump(mode='json')
    for field, keys in [('meals', ('date_text', 'slot')), ('menu_requests', ('date_text', 'slot')), ('pantry', ('kind', 'ingredient', 'date_text', 'slot'))]:
        for patch in extracted.model_dump(mode='json')[field]:
            if field == 'pantry' and patch['kind'] == 'measured' and patch.get('quantity') is not None and patch.get('unit'):
                result[field] = [old for old in result[field] if old['kind'] not in ('coverage', 'empty')
                                 or ingredient_key(old['ingredient']) != ingredient_key(patch['ingredient'])]
            index = next((i for i, old in enumerate(result[field]) if identity(old, keys) == identity(patch, keys)), None)
            # An explicit correction of a single meal moves the draft instead
            # of silently adding a second meal to the eventual confirmation.
            if index is None and replace_single_target and field in ('meals', 'menu_requests') and len(result[field]) == 1 and len(getattr(extracted, field)) == 1:
                index = 0
            # Resolve a single slot-less draft after asking which meal it means.
            # Multiple unresolved meals must not be guessed or collapsed.
            if index is None and field in ('meals', 'menu_requests') and patch.get('slot'):
                unresolved = [i for i, old in enumerate(result[field])
                              if old.get('slot') is None
                              and identity(old, ('date_text',)) == identity(patch, ('date_text',))]
                if len(unresolved) == 1:
                    index = unresolved[0]
            if index is None:
                result[field].append(patch)
            else:
                old = result[field][index]
                for key, value in patch.items():
                    if value is not None and value != []:
                        if key in ('absent_names', 'present_names'):
                            retained = [name for name in old.get(key, []) if not any(
                                ' ' not in name and ' ' in full and name.casefold() == full.split()[0].casefold()
                                for full in value)]
                            value = list(dict.fromkeys(retained + value))
                        old[key] = value
                # A person cannot remain both away and present after a correction.
                if field == 'meals':
                    for chosen, opposite in [('present_names', 'absent_names'), ('absent_names', 'present_names')]:
                        names = {name.casefold() for name in patch.get(chosen, [])}
                        old[opposite] = [name for name in old.get(opposite, []) if name.casefold() not in names]
    result['question'] = extracted.question
    # Old suggestions are recalculated; they are not silent authorizations.
    result['menus'] = []
    return AssistantIntent.model_validate(result).model_dump(mode='json')


def run_workflow(model, context, messages, previous, prepare_planning):
    # Strip persistence keys and prior model prose from extraction history.
    safe_messages = [{'role': row['role'], 'content': row['content']} for row in messages]
    safe_previous = {key: value for key, value in (previous or {}).items() if key not in ('menus', 'question')}
    payload = {'context': context, 'messages': safe_messages, 'previous_intent': safe_previous}

    def extract(state):
        value = model.complete(Extraction, HOUSEHOLD, {**payload, 'context': {
            key: value for key, value in context.items() if key != 'ingredients'}})
        value = dietary_directive(value, messages[-1]['content'], context)
        intent = merge(previous, value, context, replace_single_target=bool(re.search(r'\binstead\b|\brather than\b', messages[-1]['content'], re.I)))
        return {'intent': intent, 'question': value.question, 'steps': ['Household Request Agent']}

    def pantry(state):
        current = state.get('intent', previous)
        value = model.complete(Extraction, PANTRY, {**payload, 'previous_intent': current, 'context': {
            key: value for key, value in context.items() if key not in ('diners', 'signed_in_name')}})
        intent = merge(current, value, context)
        return {'intent': intent, 'question': value.question,
                'steps': state.get('steps', []) + ['Pantry & Grocery Agent']}

    def planning(state):
        try:
            planning_context = prepare_planning(AssistantIntent.model_validate(state['intent']))
        except Clarification as error:
            return {'question': error.question}
        value = model.complete(MenuOutput, PLANNING, {
            'context': {'timezone': context['timezone']}, 'planning': planning_context,
            # Extraction has intentionally narrow fields. Preserve qualitative
            # requests (e.g. avoid Friday's menu) across a slot clarification.
            # Do not repeat assistant prose or unrelated household records.
            'user_requests': [row['content'][:4000] for row in safe_messages
                              if row['role'] == 'user'][-3:]})
        menus = value.model_dump(mode='json')['menus']
        for menu in menus:
            menu['reason'] = GROUNDED_REASON
        intent = {**state['intent'], 'menus': menus}
        return {'intent': intent, 'steps': state['steps'] + ['Meal Planning Agent']}

    graph = StateGraph(State)
    graph.add_node('household_request', extract)
    graph.add_node('meal_planning', planning)
    graph.add_node('pantry_grocery', pantry)
    latest = messages[-1]['content'].lower()
    entry = 'pantry_grocery' if context['surface'] == 'pantry' or (context['role'] == 'cook' and re.search(r'\b(container|checked|stock|enough|delivery|arrived|left|pantry|empty|remaining)\b', latest)) else 'household_request'
    graph.add_edge(START, entry)
    def after_household(state):
        if state.get('question'):
            return END
        if state['intent']['pantry']:
            return 'pantry_grocery'
        return 'meal_planning' if state['intent']['menu_requests'] else END
    def after_pantry(state):
        return 'meal_planning' if not state.get('question') and state['intent']['menu_requests'] else END
    graph.add_conditional_edges('household_request', after_household)
    graph.add_conditional_edges('pantry_grocery', after_pantry)
    graph.add_edge('meal_planning', END)
    return graph.compile().invoke({'steps': []}, {'recursion_limit': 6})
