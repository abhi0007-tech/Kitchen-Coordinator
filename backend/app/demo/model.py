"""Deterministic offline examples, never a provider-failure fallback."""
import re


class DemoModel:
    """Explicit offline demo, limited to documented examples; never a failure fallback.

    Integration tests additionally inject scripted Pydantic outputs, so correctness
    of permissions/calculations does not depend on this small language parser.
    """
    mode = 'demo'

    def complete(self, schema, instructions, payload):
        if schema.__name__ == 'DishIdeas':
            return schema(choices=[{'recipe_id': r['id'], 'reason': 'Offline example matching this meal and its dietary checks.'}
                                   for r in payload['planning']['meals'][0]['candidates'][:3]])
        if schema.__name__ == 'WeeklyOutput':
            return schema(menus=weekly_example(payload))
        if schema.__name__ == 'MenuOutput':
            menus = []
            for meal in payload['planning']['meals']:
                candidates = meal['candidates']
                if 'non_vegetarian' in meal.get('requested_dietary_tags', []):
                    main = next((r for r in candidates if 'non_vegetarian' in r['dietary_tags']), None)
                    chosen = [main] if main else []
                    if main and meal['slot'] != 'breakfast' and main['slug'] != 'chicken-pulao':
                        side = next((r for r in candidates if r['slug'] == 'jeera-rice'), None)
                        if side:
                            chosen.append(side)
                else:
                    chosen = [r for name in ['dal-tadka', 'jeera-rice', 'aloo-gobi'] for r in candidates if r['slug'] == name][:2]
                    if not chosen and candidates:
                        chosen = [candidates[0]]
                if meal.get('available_minutes'):
                    while chosen and sum(r['total_minutes'] for r in chosen) > meal['available_minutes']:
                        chosen.pop()
                if chosen:
                    menus.append({'date_text': meal['meal_date'], 'slot': meal['slot'],
                                  'recipe_names': [r['slug'] for r in chosen],
                                  'reason': 'These catalog dishes fit the dietary checks; quantities and sequential times are calculated by FastAPI.'})
            return schema(menus=menus)
        text = ' '.join(message['content'] for message in payload['messages'] if message['role'] == 'user').lower()
        for word, value in [('one', 1), ('two', 2), ('three', 3), ('four', 4), ('five', 5),
                            ('six', 6), ('seven', 7), ('eight', 8), ('nine', 9), ('ten', 10), ('twelve', 12)]:
            text = re.sub(r'\b' + word + r'\b', str(value), text)
        context = payload['context']
        # A calendar date is not a meal selection. Never silently choose dinner.
        selected_slot = next((s for s in ['breakfast', 'lunch', 'dinner'] if re.search(r'\b' + s + r'\b', text)), context.get('slot'))
        slot = selected_slot or ('dinner' if 'tonight' in text else None)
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
            count = re.search(r'(\d+)\s*(?:(?:extra|additional|more)\s+)?(guests|people|diners|total)\b', text)
            if count:
                number, noun = count.groups()
                kind = 'total' if noun == 'total' or re.search(r'\btotal\b', text) else 'additional' if noun == 'guests' or re.search(r'\b(extra|additional|more)\b', text) else 'ambiguous'
                change = {'date_text': date_text, 'slot': slot, 'count': int(number), 'count_kind': kind}
                clock = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)', text)
                if clock:
                    hour, minute, ampm = clock.groups(); hour = int(hour) % 12 + (12 if ampm == 'pm' else 0)
                    change['serving_time'] = f'{hour:02}:{minute or "00"}'
                nonveg = bool(re.search(r'\bnon[\s-]*(?:vegetarian|veg)\b', text))
                veg_text = re.sub(r'\bnon[\s-]*(?:vegetarian|veg)\b', '', text)
                mixed = nonveg and bool(re.search(r'\b(?:vegetarian|veg)\b', veg_text))
                guest_only = bool(re.search(r'\b(?:guests? only|guest count only|only (?:update|change) (?:the )?guests?)\b', last_user))
                whole_veg = (not re.search(r'\bnon[\s-]*(?:vegetarian|veg)\b', last_user)
                             and bool(re.search(r'\b(?:vegetarian only|whole meal vegetarian|all vegetarian)\b', last_user)))
                if whole_veg or (not nonveg and re.search(r'\bvegetarian\b', text)):
                    change.update(dietary_rule='Vegetarian', dietary_tags=['vegetarian'])
                budget = re.search(r'(?:₹|rs\.?\s*|budget\s*)([\d,]+)', text)
                if budget:
                    change.update(budget=budget.group(1).replace(',', ''), is_party=True)
                if kind == 'additional' and clock:
                    change['is_party'] = True
                meals.append(change)
                if mixed and not (guest_only or whole_veg) and slot:
                    return schema(meals=meals, question='Separate vegetarian and non-vegetarian portions are not supported yet. Should the whole meal be vegetarian, or should I only update the guest count? Reply "vegetarian only" or "guests only".')
            if any(word in text for word in ['menu', 'suggest', 'dishes']):
                servings = re.search(r'for\s+(\d+)', text)
                nonveg_request = bool(re.search(r'\bnon[\s-]*(?:vegetarian|veg)\b|\b(?:chicken|meat|eggs?)\b', text))
                if last_user.strip() in {'vegetarian', 'vegetarian alternative', 'vegetarian only', 'veg only'}:
                    nonveg_request = False
                menu_requests.append({'date_text': date_text, 'slot': slot,
                                      'desired_servings': int(servings.group(1)) if servings else None,
                                      'dietary_tags': ['non_vegetarian'] if nonveg_request else ['vegetarian'] if re.search(r'\b(?:vegetarian|veg)\b', text) else []})
        return schema(meals=meals, menu_requests=menu_requests, pantry=pantry)


def weekly_example(payload):
    """Explicit sample menus; never substituted for a failed live LLM call."""
    catalog = {r['id']: r for r in payload['catalog']}
    starches = {'jeera-rice', 'whole-wheat-roti', 'cucumber-raita'}
    menus = []
    for index, target in enumerate(payload['targets']):
        eligible = [catalog[r] for r in target['eligible_ids']]
        mains = [r for r in eligible if r['slug'] not in starches] or eligible
        seasonal = [r for r in mains if payload['guide']['season'] in r['season_hints']]
        # Alternate seasonal dishes with the wider collection for variety.
        choices = seasonal if seasonal and index % 2 == 0 else mains
        if payload['guide']['region'] == 'South India' and target['slot'] == 'breakfast' and index % 3 == 0:
            choices = [r for r in mains if r['slug'] == 'idli-sambar'] or choices
        first = choices[index % len(choices)]
        chosen = [first]
        if target['slot'] != 'breakfast' and first['slug'] not in {'vegetable-khichdi', 'vegetable-pulao', 'chicken-pulao'}:
            side = next((r for r in eligible if r['slug'] == ('jeera-rice' if index % 2 else 'whole-wheat-roti')
                         and first['total_minutes'] + r['total_minutes'] <= payload['available_minutes']), None)
            if side:
                chosen.append(side)
        menus.append({'date': target['date'], 'slot': target['slot'], 'recipe_ids': [r['id'] for r in chosen],
                      'reason': 'Sample Indian menu matching this meal’s dietary checks and preparation limit.'})
    return menus


