"""Pure dietary validation, ingredient scaling and sequential cook estimates."""

from datetime import datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo

from app.features.recipes.ingredients import scale_ingredients


TAG_NAMES = {"vegetarian": "vegetarian", "vegan": "vegan", "gluten_free": "gluten-free", "dairy_free": "dairy-free", "nut_free": "nut-free"}


def dietary_checks(description, explicit_tags):
    """Bridge Phase 2's simple descriptions to explicit, deterministic checks.

    No AI/free-form interpretation: unknown mandatory dietary rules fail closed.
    New/complex rules should use the visible structured checkboxes.
    """
    text = description.lower().replace("-", " ")
    tags = set(explicit_tags)
    if re.search(r"\bvegan\b", text):
        tags.add("vegan")
    if re.search(r"\bvegetarian\b|\bveg(?:etarian)? only\b", text) and not re.search(r"\bnon\s+vegetarian\b|\bnon\s+veg\b", text):
        tags.add("vegetarian")
    for phrase, tag in [("gluten free", "gluten_free"), ("dairy free", "dairy_free"), ("nut free", "nut_free"), ("no peanuts", "nut_free"), ("no nuts", "nut_free")]:
        if phrase in text:
            tags.add(tag)
    return sorted(tags)


def mandatory_rules(meal):
    rules = [(rule["description"], rule.get("required_tags", []), rule["id"])
             for rule in meal["applicable_rules"] if rule["category"] == "dietary" and rule["strictness"] == "required"]
    if meal["dietary_rule"] or meal.get("dietary_tags"):
        rules.append((meal["dietary_rule"] or "Meal-specific dietary checks", meal.get("dietary_tags", []), None))
    return rules


def rule_checks(description, explicit):
    required = set(dietary_checks(description, explicit))
    text = description.lower().replace('-', ' ')
    if re.search(r'\bnon\s+(?:vegetarian|veg)\b', text):
        required.add('non_vegetarian')
        remaining = re.sub(r'\bnon\s+(?:vegetarian|veg)\b', '', text)
        if re.search(r'\bvegetarian\b|\bveg only\b', remaining):
            required.add('vegetarian')
    return sorted(required)


def rule_conflicts(meal):
    rules = mandatory_rules(meal)
    veg = [description for description, tags, _ in rules if {'vegetarian', 'vegan'} & set(rule_checks(description, tags))]
    nonveg = [description for description, tags, _ in rules if 'non_vegetarian' in rule_checks(description, tags)]
    if not veg or not nonveg:
        return []
    descriptions = list(dict.fromkeys(veg + nonveg))
    return [{'recipe_id': None, 'recipe_name': None, 'rule_id': None, 'rule': '; '.join(descriptions),
             'message': 'Conflicting mandatory dietary rules: ' + '; '.join(f'"{text}"' for text in descriptions)
                        + '. The household must resolve these rules before a menu can be saved.'}]


def menu_conflicts(meal, recipes):
    rules = mandatory_rules(meal)
    conflicts = rule_conflicts(meal)
    if conflicts:
        return conflicts
    for recipe in recipes:
        for description, explicit, rule_id in rules:
            # Non-vegetarian text is recognized for conflict reporting above,
            # not a new policy requiring every side dish to contain meat.
            required = dietary_checks(description, explicit)
            missing = [tag for tag in required if tag not in recipe["dietary_tags"]]
            if missing or not required:
                reason = (f"requires {', '.join(TAG_NAMES[tag] for tag in missing)}"
                          if required else "needs an explicit dietary check before this menu can be validated")
                conflicts.append({"recipe_id": recipe["id"], "recipe_name": recipe["name"],
                                  "rule_id": rule_id, "rule": description,
                                  "message": f'{recipe["name"]} conflicts with "{description}": {reason}.'})
    return conflicts


def enrich_menu(meal, recipes, timezone_name):
    conflicts = menu_conflicts(meal, recipes)
    menu = []
    for recipe in recipes:
        ingredients = scale_ingredients(recipe, meal["portions"])
        review = [item for item in conflicts if item["recipe_id"] in (None, recipe["id"])]
        menu.append({**recipe, "ingredients": ingredients, "servings": meal["portions"],
                     "needs_review": bool(review), "conflicts": review})
    tasks = []
    status = "skipped" if meal["skipped"] else "no_portions" if meal["portions"] == 0 else "choose_dishes" if not menu else "time_needed" if not meal["serving_time"] else "ready"
    if meal.get('completed_at'):
        status = 'completed'
    if status == "ready":
        zone = ZoneInfo(timezone_name)
        deadline = datetime.combine(meal["meal_date"], meal["serving_time"], tzinfo=zone)
        # Prep + cooking are one non-overlapping block per dish, in saved order.
        cursor = deadline.astimezone(timezone.utc) - timedelta(minutes=sum(recipe["total_minutes"] for recipe in recipes))
        for recipe in recipes:
            finish = cursor + timedelta(minutes=recipe["total_minutes"])
            tasks.append({"recipe_id": recipe["id"], "recipe_name": recipe["name"],
                          "estimated_start": cursor.astimezone(zone), "estimated_finish": finish.astimezone(zone),
                          "prep_minutes": recipe["prep_minutes"], "cook_minutes": recipe["cook_minutes"],
                          "total_minutes": recipe["total_minutes"],
                          "needs_review": any(item["recipe_id"] in (None, recipe["id"]) for item in conflicts)})
            cursor = finish
    return {"menu": menu, "menu_conflicts": conflicts, "needs_review": bool(conflicts),
            "schedule_status": status, "cooking_tasks": tasks, "timezone": timezone_name,
            "schedule_note": ""}


def schedule_one_cook(meals):
    """Allocate saved meals backwards by serving deadline without overlap.

    Call with all saved household menus, even for a one-day/one-meal response,
    so estimates do not change merely because the requested window changes.
    """
    ready = [meal for meal in meals if meal["cooking_tasks"]]
    ready.sort(key=lambda meal: (meal["cooking_tasks"][-1]["estimated_finish"].astimezone(timezone.utc),
                                 ("breakfast", "lunch", "dinner").index(meal["slot"])), reverse=True)
    next_start = None
    for meal in ready:
        tasks = meal["cooking_tasks"]
        finish = tasks[-1]["estimated_finish"].astimezone(timezone.utc)
        if next_start is not None and finish > next_start:
            shift = finish - next_start
            zone = ZoneInfo(meal["timezone"])
            for task in tasks:
                for key in ("estimated_start", "estimated_finish"):
                    task[key] = (task[key].astimezone(timezone.utc) - shift).astimezone(zone)
            meal["schedule_note"] = "Estimated earlier finish to keep one cook available for another meal."
        next_start = tasks[0]["estimated_start"].astimezone(timezone.utc)
