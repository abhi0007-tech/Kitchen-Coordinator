"""Allowlisted provider context. Domain records remain server-side."""

from app.features.pantry.units import ingredient_key


def fields(row, names):
    return {name: row[name] for name in names if name in row}


def extraction_context(resolver):
    selected = None
    context = resolver.context
    if context.get('meal_date') and context.get('slot'):
        key = resolver.target(context['meal_date'], context['slot'])
        selected = fields(resolver.before[key], ('meal_date', 'slot', 'portions', 'serving_time', 'is_party'))
    result = {**fields(context, ('surface', 'meal_date', 'slot')), 'today': resolver.anchor,
            'timezone': resolver.house.timezone, 'role': resolver.member.role,
            'selected_meal': selected,
            # Names/units aid extraction; balances, spending and order history
            # are resolved on the server, not necessary to parse an observation.
            'ingredients': sorted(resolver.known_ingredients)}
    if resolver.member.role == 'household':
        result['diners'] = [{'name': diner.name, 'meal_slots': diner.meal_slots} for diner in resolver.diners]
    return result


def planning_context(meals, pantry):
    result = []
    for meal in meals:
        candidates = [fields(recipe, ('id', 'slug', 'name', 'dietary_tags', 'total_minutes', 'meal_slots', 'season_hints', 'region_hint', 'dish_role')) | {
            'ingredients': [fields(item, ('name', 'unit')) for item in recipe['ingredients']]}
            for recipe in meal['candidates']]
        ingredients = {ingredient_key(item['name']) for recipe in candidates for item in recipe['ingredients']}
        result.append(fields(meal, ('meal_date', 'slot', 'portions', 'serving_time', 'is_party', 'dietary_rule',
                                   'dietary_tags', 'attending_members', 'guest_count', 'budget',
                                   'existing_menu', 'requested_dishes', 'available_minutes', 'unavailable_ingredients',
                                   'guide', 'recent_menus', 'requested_dietary_tags')) | {
            'rules': [fields(rule, ('category', 'strictness', 'description', 'required_tags', 'weekly_count')) for rule in meal['rules']],
            'previous_conflicts': [fields(conflict, ('recipe_name', 'rule', 'message')) for conflict in meal['previous_conflicts']],
            'candidates': candidates,
            'pantry': [fields(row, ('ingredient_key', 'unit', 'state', 'quantity'))
                       for row in pantry if row['ingredient_key'] in ingredients]})
    return {'meals': result}
