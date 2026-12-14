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
                    mains = [r for r in candidates if r.get('dish_role') != 'accompaniment']
                    main = next((r for r in mains if r['slug'] == 'dal-tadka'), next(iter(mains or candidates), None))
                    chosen = [main] if main else []
                    if main and meal['slot'] != 'breakfast' and main['slug'] not in {'vegetable-khichdi', 'vegetable-pulao', 'chicken-pulao'}:
                        side = next((r for r in candidates if r['slug'] == 'jeera-rice' and r['id'] != main['id']), None)
                        if side:
                            chosen.append(side)
                if meal.get('available_minutes'):
                    while chosen and sum(r['total_minutes'] for r in chosen) > meal['available_minutes']:
                        chosen.pop()
                if chosen:
                    menus.append({'date_text': meal['meal_date'], 'slot': meal['slot'],
                                  'recipe_names': [r['slug'] for r in chosen],
                                  'reason': 'These catalog dishes fit the dietary checks; quantities and sequential times are calculated by FastAPI.'})
            return schema(menus=menus)
        text = ' '.join(message['content'] for message in payload['messages'] if message['role'] == 'user').lower()
        latest = payload['messages'][-1]['content'].lower()
        for word, value in [('zero', 0), ('one', 1), ('two', 2), ('three', 3), ('four', 4), ('five', 5),
                            ('six', 6), ('seven', 7), ('eight', 8), ('nine', 9), ('ten', 10), ('twelve', 12)]:
            text = re.sub(r'\b' + word + r'\b', str(value), text)
            latest = re.sub(r'\b' + word + r'\b', str(value), latest)
        context = payload['context']
        # A calendar date is not a meal selection. Never silently choose dinner.
        selected_slot = next((s for s in ['breakfast', 'lunch', 'dinner'] if re.search(r'\b' + s + r'\b', latest)),
                             next((s for s in ['breakfast', 'lunch', 'dinner'] if re.search(r'\b' + s + r'\b', text)), context.get('slot')))
        slot = selected_slot or ('dinner' if 'tonight' in text else None)
        last_user = payload['messages'][-1]['content'].lower()
        last_question = payload['messages'][-2]['content'].lower() if len(payload['messages']) > 1 else ''
        if re.search(r'(?<!\w)-\s*\d', latest):
            return schema(question='Usable stock and received quantities cannot be negative. What non-negative quantity did you check?')
        if 'balance was on hand before' in last_question:
            prior_receipt = next((obs for obs in payload.get('previous_intent', {}).get('pantry', []) if obs['kind'] == 'receipt'), None)
            measured = re.search(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l|count)\b', last_user)
            if prior_receipt and measured:
                return schema(pantry=[{'kind': 'measured', 'ingredient': prior_receipt['ingredient'],
                                       'quantity': measured[1], 'unit': measured[2]}])
        meals, menu_requests, pantry = [], [], []
        previous_meals = payload.get('previous_intent', {}).get('meals', [])
        date_pattern = r'\b(?:\d{4}-\d{2}-\d{2}|day after tomorrow|tomorrow|tonight|today|(?:next |this )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b'
        dates = re.findall(date_pattern, latest) or re.findall(date_pattern, text)
        date_text = dates[-1] if dates else previous_meals[-1]['date_text'] if previous_meals else context.get('meal_date') or 'today'
        if context.get('surface') == 'pantry' or any(word in text for word in ['container', 'checked', 'left', 'on hand', 'enough', 'stock', 'arrived', 'delivery', 'empty', 'remaining', 'available']):
            from app.features.pantry.units import ALIASES, UNITS, ingredient_key
            names = set(context.get('ingredients', [])) | set(ALIASES) | {'rice', 'dal', 'cumin', 'milk'}
            def ingredients_in(value):
                return {ingredient_key(name): name for name in sorted(names, key=len)
                        if re.search(r'\b' + re.escape(name) + r'\b', value)}
            matches = ingredients_in(latest) or ingredients_in(text)
            if len(matches) > 1:
                return schema(question='Please check one ingredient at a time. Which ingredient and usable quantity should I record first?')
            ingredient = next(iter(matches.values()), '')
            if not ingredient:
                return schema(question='Which ingredient are you checking?')
            # Order references and dates are identifiers, never delivered amounts.
            quantity_text = re.sub(r'order\s*#?\s*\d+|\d{4}-\d{2}-\d{2}', '', text)
            quantity_text = re.sub(r'\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b', '', quantity_text)
            unit_pattern = '|'.join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
            if re.search(r'(?<!\w)-\s*\d', quantity_text) and not re.search(r'\d+(?:\.\d+)?\s*(?:' + unit_pattern + r')\b', latest):
                return schema(question='Please give the corrected non-negative usable quantity and unit.')
            if len(re.findall(r'(\d+(?:\.\d+)?)\s*(' + unit_pattern + r')\b', latest)) > 1:
                return schema(question='Which quantity is the usable balance or the amount delivered? Please record one observation at a time.')
            matched = re.findall(r'(\d+(?:\.\d+)?)\s*(' + unit_pattern + r')\b', quantity_text)
            bare = re.findall(r'\b\d+(?:\.\d+)?\b', quantity_text)
            quantity, unit = matched[-1] if matched else (bare[-1], None) if bare else (None, None)
            if latest.strip() in UNITS:
                unit = latest.strip()
            measured_correction = bool(re.search(r'\b(?:checked|measured|actually|now|instead)\b', latest)
                                       and re.search(r'\d+(?:\.\d+)?\s*(?:' + unit_pattern + r')\b', latest))
            if any(word in text for word in ['delivery', 'arrived']):
                order = re.findall(r'order\s*#?\s*(\d+)', text)
                order_reference = order[-1] if order else None
                if 'which existing' in last_question and re.fullmatch(r'#?\d+', latest.strip()):
                    order_reference = latest.strip().lstrip('#')
                    # A reply identifying an order supplies no new quantity.
                    quantity = None
                pantry.append({'kind': 'receipt', 'ingredient': ingredient, 'quantity': quantity,
                               'unit': unit or None, 'order_reference': order_reference})
            elif 'enough' in text and not measured_correction:
                pantry.append({'kind': 'coverage', 'ingredient': ingredient, 'date_text': date_text, 'slot': slot})
            elif ('out of stock' in text or 'empty' in text or 'unavailable' in text) and not measured_correction:
                pantry.append({'kind': 'empty', 'ingredient': ingredient})
                if context.get('meal_date') and any(word in text for word in ['suggest', 'alternative', 'replace', 'substitute']):
                    menu_requests.append({'date_text': context['meal_date'], 'slot': slot, 'unavailable_ingredients': [ingredient]})
            else:
                pantry.append({'kind': 'measured', 'ingredient': ingredient, 'quantity': quantity, 'unit': unit or None})
        else:
            returning = bool(re.search(r'\b(?:back|eating at home|will eat|not (?:away|out|absent))\b', latest))
            if re.search(r'\b(?:out|away|absent)\b', text) or returning:
                names = [person['name'] for person in context.get('diners', []) if re.search(r'\b' + re.escape(person['name'].lower()) + r'\b', text)]
                if re.search(r'\bi\b|\bme\b', text):
                    names.insert(0, 'I')
                if names:
                    away_date = 'friday' if 'friday' in text and 'saturday' in text else date_text
                    slots = ['breakfast', 'lunch', 'dinner'] if re.search(r'\ball (?:day|meals)\b', text) else [slot]
                    meals.extend({'date_text': away_date, 'slot': s,
                                  'present_names' if returning else 'absent_names': names} for s in slots)
            count_pattern = r'(\d+)\s*(?:(?:extra|additional|more)\s+)?(guests|people|diners|total)\b'
            count_text = latest if re.search(count_pattern, latest) else text
            count = re.search(count_pattern, count_text)
            if count:
                number, noun = count.groups()
                kind = 'total' if noun == 'total' or re.search(r'\btotal\b', count_text) else 'additional' if noun == 'guests' or re.search(r'\b(extra|additional|more)\b', count_text) else 'ambiguous'
                change = {'date_text': date_text, 'slot': slot, 'count': int(number), 'count_kind': kind}
                clock = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)', latest) or re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)', text)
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
                tags = list(dict.fromkeys(change.get('dietary_tags', []) + dietary_tags(text, nonveg=nonveg)))
                if tags:
                    change.update(dietary_tags=tags, dietary_rule=', '.join(tags).replace('_', ' '))
                budget = re.search(r'(?:₹|rs\.?\s*|budget\s*)([\d,]+)', text)
                if budget:
                    change.update(budget=budget.group(1).replace(',', ''), is_party=True)
                if kind == 'additional' and clock:
                    change['is_party'] = True
                meals.append(change)
                if mixed and not (guest_only or whole_veg) and slot:
                    return schema(meals=meals, question='Separate vegetarian and non-vegetarian portions are not supported yet. Should the whole meal be vegetarian, or should I only update the guest count? Reply "vegetarian only" or "guests only".')
            wants_menu = any(word in text for word in ['menu', 'suggest', 'dishes'])
            if not count:
                change = {'date_text': date_text, 'slot': slot}
                reopening = bool(re.search(r'\b(?:unskip|resume cooking|cook after all|do not skip|don.t skip)\b', latest))
                if reopening:
                    change['skipped'] = False
                elif re.search(r'\bskip\b|\bno cooking\b|\b(?:we|everyone|household)\b.*\beating out\b', text):
                    change['skipped'] = True
                if not wants_menu:
                    tags = dietary_tags(text)
                    if tags:
                        change.update(dietary_tags=tags, dietary_rule=', '.join(tags).replace('_', ' '))
                clock = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)', latest)
                if clock:
                    hour, minute, ampm = clock.groups()
                    change['serving_time'] = f'{int(hour) % 12 + (12 if ampm == "pm" else 0):02}:{minute or "00"}'
                if len(change) > 2:
                    meals.append(change)
            if any(word in text for word in ['menu', 'suggest', 'dishes']):
                servings = re.search(r'for\s+(\d+)', text)
                nonveg_request = bool(re.search(r'\bnon[\s-]*(?:vegetarian|veg)\b|\b(?:chicken|meat|eggs?)\b', text))
                menu_text = text
                if last_user.strip() in {'vegetarian', 'vegetarian alternative', 'vegetarian only', 'veg only'}:
                    nonveg_request = False
                    menu_text = last_user
                menu_requests.append({'date_text': date_text, 'slot': slot,
                                      'desired_servings': int(servings.group(1)) if servings else None,
                                      'dietary_tags': list(dict.fromkeys((['non_vegetarian'] if nonveg_request else []) + dietary_tags(menu_text, nonveg=nonveg_request)))})
                minutes = re.search(r'\b(?:under|within|in|at most|max)\s+(\d+)\s*(?:minutes?|mins?)\b', text)
                if minutes:
                    menu_requests[-1]['available_minutes'] = int(minutes[1])
        if not meals and not menu_requests and not pantry:
            return schema(question='The offline demo supports meal attendance, guests, dietary instructions, dish suggestions and ingredient checks. Which date and meal would you like to plan? For other requests, use the manual screens or live AI mode.')
        return schema(meals=meals, menu_requests=menu_requests, pantry=pantry)


def dietary_tags(text, *, nonveg=False):
    tags = []
    if not nonveg and not re.search(r'\bnon[\s-]*(?:vegetarian|veg)\b', text) and re.search(r'\b(?:vegetarian|veg)\b', text):
        tags.append('vegetarian')
    for pattern, tag in [(r'\bvegan\b', 'vegan'), (r'\bgluten[ -]free\b', 'gluten_free'),
                         (r'\bdairy[ -]free\b', 'dairy_free'), (r'\bnut[ -]free\b|\bno nuts\b|\bno peanuts\b', 'nut_free')]:
        if re.search(pattern, text):
            tags.append(tag)
    return tags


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


