"""One server-side, configurable structured model; no provider errors or keys leak."""
import json
import os
import re

import httpx
from fastapi import Depends
from sqlalchemy.orm import Session
from app.auth import current_user
from app.database import get_db
from app.models import User


class ModelUnavailable(Exception):
    pass


class ProviderModel:
    mode = 'provider'

    def complete(self, schema, instructions, payload):
        key = os.getenv('LLM_API_KEY') or os.getenv('OPENAI_API_KEY')
        if not key:
            raise ModelUnavailable('The assistant is not configured. Manual forms are available.')
        try:
            with httpx.Client(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
                response = client.post(os.getenv('LLM_BASE_URL', 'https://api.openai.com/v1').rstrip('/') + '/chat/completions',
                    headers={'Authorization': f'Bearer {key}'}, json={
                        'model': os.getenv('LLM_MODEL', 'gpt-4o-mini'), 'store': False,
                        'messages': [{'role': 'system', 'content': instructions},
                                     {'role': 'user', 'content': json.dumps(payload, default=str)}],
                        'response_format': {'type': 'json_schema', 'json_schema': {
                            'name': schema.__name__, 'strict': False, 'schema': schema.model_json_schema()}},
                    })
            response.raise_for_status()
            if len(response.content) > 2_000_000:
                raise ValueError('Oversized model response')
            choice = response.json()['choices'][0]
            if choice.get('finish_reason') != 'stop' or choice['message'].get('refusal'):
                raise ValueError('Incomplete or refused model response')
            return schema.model_validate_json(choice['message']['content'])
        except Exception:
            # Do not return raw provider bodies, prompts, credential values or URLs.
            raise ModelUnavailable('The assistant could not finish this request. Your saved kitchen data is unchanged; use the manual forms or retry.') from None


class DemoModel:
    """Explicit offline demo, limited to documented examples; never a failure fallback.

    Integration tests additionally inject scripted Pydantic outputs, so correctness
    of permissions/calculations does not depend on this small language parser.
    """
    mode = 'demo'

    def complete(self, schema, instructions, payload):
        if schema.__name__ == 'MenuOutput':
            menus = []
            for meal in payload['planning']['meals']:
                candidates = meal['candidates']
                chosen = [r for name in ['dal-tadka', 'jeera-rice', 'aloo-gobi'] for r in candidates if r['slug'] == name][:2]
                if meal.get('available_minutes'):
                    while chosen and sum(r['total_minutes'] for r in chosen) > meal['available_minutes']:
                        chosen.pop()
                if chosen:
                    menus.append({'date_text': meal['meal_date'], 'slot': meal['slot'],
                                  'recipe_names': [r['slug'] for r in chosen],
                                  'reason': 'These catalog dishes fit the dietary checks; quantities and sequential times are calculated by FastAPI.'})
            return schema(menus=menus)
        text = ' '.join(message['content'] for message in payload['messages'] if message['role'] == 'user').lower()
        text = re.sub(r'\beight\b', '8', text)
        context = payload['context']
        slot = context.get('slot') or 'dinner'
        last_user = payload['messages'][-1]['content'].lower()
        last_question = payload['messages'][-2]['content'].lower() if len(payload['messages']) > 1 else ''
        if 'balance was on hand before' in last_question:
            prior_receipt = next((obs for obs in payload.get('previous_intent', {}).get('pantry', []) if obs['kind'] == 'receipt'), None)
            measured = re.search(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l|count)\b', last_user)
            if prior_receipt and measured:
                return schema(pantry=[{'kind': 'measured', 'ingredient': prior_receipt['ingredient'],
                                       'quantity': measured[1], 'unit': measured[2]}])
        meals, menu_requests, pantry = [], [], []
        previous_meals = payload.get('previous_intent', {}).get('meals', [])
        date_text = next((name for name in ['saturday', 'friday', 'tomorrow', 'tonight', 'today'] if name in text), previous_meals[-1]['date_text'] if previous_meals else context.get('meal_date') or 'today')
        if any(word in text for word in ['container', 'left', 'on hand', 'enough', 'stock', 'arrived', 'delivery']):
            ingredient = next((name for name in ['rice', 'dal', 'cumin', 'milk'] if name in text), '')
            if not ingredient:
                return schema(question='Which ingredient are you checking?')
            matched = re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l|count)?\b', text)
            quantity, unit = matched[-1] if matched else (None, None)
            if any(word in text for word in ['delivery', 'arrived']):
                order = re.search(r'order\s*#?(\d+)', text)
                pantry.append({'kind': 'receipt', 'ingredient': ingredient, 'quantity': quantity,
                               'unit': unit or None, 'order_reference': order.group(1) if order else None})
            elif 'enough' in text:
                pantry.append({'kind': 'coverage', 'ingredient': ingredient, 'date_text': date_text, 'slot': slot})
            elif 'out of stock' in text or 'empty' in text:
                pantry.append({'kind': 'empty', 'ingredient': ingredient})
                if context.get('meal_date'):
                    menu_requests.append({'date_text': context['meal_date'], 'slot': slot, 'unavailable_ingredients': [ingredient]})
            else:
                pantry.append({'kind': 'measured', 'ingredient': ingredient, 'quantity': quantity, 'unit': unit or None})
        else:
            if 'friday' in text and any(word in text for word in ['out', 'away', 'absent']):
                names = [person['name'] for person in context['diners'] if re.search(r'\b' + re.escape(person['name'].lower()) + r'\b', text)]
                if re.search(r'\bi\b|\bme\b', text):
                    names.insert(0, 'I')
                meals.append({'date_text': 'friday', 'slot': slot, 'absent_names': names})
            count = re.search(r'(\d+)\s*(?:extra |additional )?(guests|people|diners|total)', text)
            if count:
                number, noun = count.groups()
                kind = 'total' if noun == 'total' or re.search(r'\btotal\b', text) else 'additional' if noun == 'guests' or re.search(r'\bextra\b|\badditional\b', text) else 'ambiguous'
                change = {'date_text': date_text, 'slot': slot, 'count': int(number), 'count_kind': kind}
                clock = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)', text)
                if clock:
                    hour, minute, ampm = clock.groups(); hour = int(hour) % 12 + (12 if ampm == 'pm' else 0)
                    change['serving_time'] = f'{hour:02}:{minute or "00"}'
                if 'vegetarian' in text:
                    change.update(dietary_rule='Vegetarian', dietary_tags=['vegetarian'])
                budget = re.search(r'(?:₹|rs\.?\s*|budget\s*)([\d,]+)', text)
                if budget:
                    change.update(budget=budget.group(1).replace(',', ''), is_party=True)
                if kind == 'additional' and clock:
                    change['is_party'] = True
                meals.append(change)
            if any(word in text for word in ['menu', 'suggest', 'dishes']):
                servings = re.search(r'for\s+(\d+)', text)
                menu_requests.append({'date_text': date_text, 'slot': slot,
                                      'desired_servings': int(servings.group(1)) if servings else None,
                                      'dietary_tags': ['vegetarian'] if 'vegetarian' in text else []})
        return schema(meals=meals, menu_requests=menu_requests, pantry=pantry)


def get_ai_model(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from app.demo import demo_for_user
    # Public sample requests remain usable without a provider key. Explicitly
    # labelled deterministic mode; never a silent fallback after model failure.
    mode = os.getenv('DEMO_AI_MODE', 'demo') if demo_for_user(db, user.id) else os.getenv('AI_MODEL_MODE', 'provider')
    return DemoModel() if mode == 'demo' else ProviderModel()
