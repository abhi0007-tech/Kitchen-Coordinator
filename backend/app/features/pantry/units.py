"""Canonical ingredient names and compatible unit conversion."""

from decimal import Decimal, localcontext
import re


ALIASES = {"rice": "uncooked rice", "dal": "dry dal"}


UNITS = {
    "g": ("g", "1"), "gram": ("g", "1"), "grams": ("g", "1"),
    "kg": ("g", "1000"), "kilogram": ("g", "1000"), "kilograms": ("g", "1000"),
    "mg": ("g", "0.001"),
    "ml": ("ml", "1"), "milliliter": ("ml", "1"), "milliliters": ("ml", "1"),
    "millilitre": ("ml", "1"), "millilitres": ("ml", "1"),
    "l": ("ml", "1000"), "liter": ("ml", "1000"), "liters": ("ml", "1000"),
    "litre": ("ml", "1000"), "litres": ("ml", "1000"),
    "count": ("count", "1"), "each": ("count", "1"), "piece": ("count", "1"), "pieces": ("count", "1"),
}


def ingredient_key(value):
    key = " ".join(value.casefold().split())
    if not key or len(key) > 100:
        raise ValueError("Enter an ingredient name of 1 to 100 characters.")
    return ALIASES.get(key, key)


def unit_conversion(value):
    key = " ".join(value.casefold().split())
    if not re.fullmatch(r"[a-z][a-z0-9 /-]{0,31}", key):
        raise ValueError("Enter a unit such as g, kg, ml, l, count, or cups.")
    unit, factor = UNITS.get(key, (key, "1"))
    return unit, Decimal(factor)


def canonical(name, unit, quantity):
    unit, factor = unit_conversion(unit)
    with localcontext() as context:
        context.prec = 50
        return ingredient_key(name), unit, None if quantity is None else Decimal(quantity) * factor
