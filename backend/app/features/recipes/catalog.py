"""Repeatable recipe seeds and read-only base recipe serialization."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.quantities import decimal_text
from app.features.recipes.indian_catalog import INDIAN_RECIPES, planning_hints
from app.features.recipes.models import Recipe, RecipeIngredient


VEG = ["vegetarian", "gluten_free", "nut_free"]


VEGAN = [*VEG, "vegan", "dairy_free"]


SEED_RECIPES = [
    {"slug": "dal-tadka", "name": "Dal tadka", "dietary_tags": VEG, "base_servings": 4,
     "prep_minutes": 10, "cook_minutes": 30,
     "ingredients": [("Dry dal", "200", "g"), ("Water", "800", "ml"), ("Ghee", "10", "g"), ("Turmeric", "0.5", "g")]},
    {"slug": "jeera-rice", "name": "Jeera rice", "dietary_tags": VEGAN, "base_servings": 4,
     "prep_minutes": 5, "cook_minutes": 20,
     "ingredients": [("Uncooked rice", "300", "g"), ("Cumin", "2", "g"), ("Water", "600", "ml"), ("Oil", "10", "ml")]},
    {"slug": "chicken-curry", "name": "Chicken curry", "dietary_tags": ["non_vegetarian", "gluten_free", "nut_free"], "base_servings": 4,
     "prep_minutes": 15, "cook_minutes": 35,
     "ingredients": [("Chicken", "500", "g"), ("Onion", "200", "g"), ("Yogurt", "100", "g"), ("Oil", "20", "ml")]},
    {"slug": "aloo-gobi", "name": "Aloo gobi", "dietary_tags": VEGAN, "base_servings": 4,
     "prep_minutes": 15, "cook_minutes": 25,
     "ingredients": [("Potatoes", "400", "g"), ("Cauliflower", "300", "g"), ("Oil", "15", "ml")]},
    {"slug": "egg-bhurji", "name": "Egg bhurji", "dietary_tags": ["non_vegetarian", "gluten_free", "dairy_free", "nut_free"], "base_servings": 4,
     "prep_minutes": 5, "cook_minutes": 10,
     "ingredients": [("Eggs", "4", "count"), ("Onion", "100", "g"), ("Oil", "10", "ml")]},
]


SEED_RECIPES += INDIAN_RECIPES


def seed_recipes(db):
    # Insert new seed recipes only; never rewrite base quantities or saved menus.
    # ON CONFLICT also makes simultaneous seed runs safe.
    for data in SEED_RECIPES:
        values = {key: value for key, value in data.items() if key != "ingredients"}
        recipe_id = db.scalar(insert(Recipe).values(**values).on_conflict_do_nothing(
            index_elements=[Recipe.slug],
        ).returning(Recipe.id))
        if recipe_id is not None:
            db.add_all(RecipeIngredient(recipe_id=recipe_id, position=index, name=name,
                                       quantity=Decimal(quantity), unit=unit)
                       for index, (name, quantity, unit) in enumerate(data["ingredients"]))
    db.flush()


def recipe_collection(db):
    ingredients = db.scalars(select(RecipeIngredient).order_by(RecipeIngredient.recipe_id, RecipeIngredient.position)).all()
    by_recipe = {}
    for item in ingredients:
        by_recipe.setdefault(item.recipe_id, []).append({
            "name": item.name, "quantity": decimal_text(item.quantity), "unit": item.unit,
        })
    return [{
        **planning_hints(recipe.slug),
        "id": recipe.id, "slug": recipe.slug, "name": recipe.name, "dietary_tags": recipe.dietary_tags,
        "base_servings": decimal_text(recipe.base_servings), "prep_minutes": recipe.prep_minutes,
        "cook_minutes": recipe.cook_minutes, "total_minutes": recipe.prep_minutes + recipe.cook_minutes,
        "ingredients": by_recipe.get(recipe.id, []),
    } for recipe in db.scalars(select(Recipe).order_by(Recipe.id))]
