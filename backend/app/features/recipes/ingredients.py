"""Shared scaling and canonical ingredient requirements for every consumer.

These functions are read-only: requirements and allocations never deduct stock.
Keep dish contributions so coverage tokens and cooking deadlines use the same
quantities as the calendar, AI preview, grocery list and completion form.
"""

from decimal import Decimal, localcontext

from app.core.quantities import decimal_text
from app.features.pantry.units import canonical


def scale_ingredients(recipe, servings):
    with localcontext() as context:
        context.prec = 50
        return [{**item, "base_quantity": item["quantity"],
                 "quantity": decimal_text(Decimal(item["quantity"]) * servings / Decimal(recipe["base_servings"]))}
                for item in recipe["ingredients"]]


def dish_requirements(menu):
    """Combine compatible repeats within each already-scaled dish, in order."""
    with localcontext() as context:
        context.prec = 50
        result = []
        for position, recipe in enumerate(menu):
            totals = {}
            for item in recipe["ingredients"]:
                key, unit, quantity = canonical(item["name"], item["unit"], item["quantity"])
                totals[key, unit] = totals.get((key, unit), Decimal(0)) + quantity
            result.extend({"ingredient_key": key, "unit": unit, "quantity": quantity,
                           "recipe_id": recipe["id"], "recipe_name": recipe["name"], "position": position}
                          for (key, unit), quantity in totals.items())
        return result


def meal_requirements(meal):
    """Totals with dish provenance; callers decide whether a meal is active."""
    result = {}
    with localcontext() as context:
        context.prec = 50
        for row in dish_requirements(meal["menu"]):
            value = result.setdefault((row["ingredient_key"], row["unit"]), {"quantity": Decimal(0), "dishes": []})
            value["quantity"] += row["quantity"]
            value["dishes"].append((row["recipe_id"], decimal_text(row["quantity"])))
    return result
