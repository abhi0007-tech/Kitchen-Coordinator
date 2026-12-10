"""Seed the Indian weekly-menu collection without replacing existing recipes.

Revision ID: c94b71e25a06
Revises: b83a32f906d1
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

revision = 'c94b71e25a06'
down_revision = 'b83a32f906d1'
branch_labels = None
depends_on = None

# Frozen data: future catalog edits must not change this migration.
RECIPES = [{'base_servings': 4,
  'cook_minutes': 15,
  'dietary_tags': ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'nut_free'],
  'ingredients': [('Flattened rice', '240', 'g'),
                  ('Peas', '100', 'g'),
                  ('Onion', '100', 'g'),
                  ('Oil', '10', 'ml')],
  'name': 'Vegetable poha',
  'prep_minutes': 10,
  'slug': 'vegetable-poha'},
 {'base_servings': 4,
  'cook_minutes': 20,
  'dietary_tags': ['vegetarian', 'vegan', 'dairy_free', 'nut_free'],
  'ingredients': [('Semolina', '240', 'g'),
                  ('Carrot', '100', 'g'),
                  ('Peas', '100', 'g'),
                  ('Oil', '10', 'ml'),
                  ('Water', '600', 'ml')],
  'name': 'Vegetable upma',
  'prep_minutes': 10,
  'slug': 'vegetable-upma'},
 {'base_servings': 4,
  'cook_minutes': 20,
  'dietary_tags': ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'nut_free'],
  'ingredients': [('Gram flour', '240', 'g'),
                  ('Onion', '100', 'g'),
                  ('Tomato', '100', 'g'),
                  ('Oil', '15', 'ml'),
                  ('Water', '300', 'ml')],
  'name': 'Besan chilla',
  'prep_minutes': 10,
  'slug': 'besan-chilla'},
 {'base_servings': 4,
  'cook_minutes': 30,
  'dietary_tags': ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'nut_free'],
  'ingredients': [('Idli batter', '600', 'g'),
                  ('Dry dal', '100', 'g'),
                  ('Carrot', '100', 'g'),
                  ('Tomato', '100', 'g'),
                  ('Water', '700', 'ml')],
  'name': 'Idli with vegetable sambar',
  'prep_minutes': 10,
  'slug': 'idli-sambar'},
 {'base_servings': 4,
  'cook_minutes': 25,
  'dietary_tags': ['vegetarian', 'gluten_free', 'nut_free'],
  'ingredients': [('Spinach', '500', 'g'),
                  ('Paneer', '300', 'g'),
                  ('Onion', '100', 'g'),
                  ('Oil', '15', 'ml')],
  'name': 'Palak paneer',
  'prep_minutes': 15,
  'slug': 'palak-paneer'},
 {'base_servings': 4,
  'cook_minutes': 40,
  'dietary_tags': ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'nut_free'],
  'ingredients': [('Cooked chickpeas', '600', 'g'),
                  ('Tomato', '200', 'g'),
                  ('Onion', '150', 'g'),
                  ('Oil', '15', 'ml')],
  'name': 'Chana masala',
  'prep_minutes': 15,
  'slug': 'chana-masala'},
 {'base_servings': 4,
  'cook_minutes': 30,
  'dietary_tags': ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'nut_free'],
  'ingredients': [('Uncooked rice', '200', 'g'),
                  ('Dry dal', '120', 'g'),
                  ('Carrot', '150', 'g'),
                  ('Peas', '100', 'g'),
                  ('Water', '1000', 'ml')],
  'name': 'Vegetable khichdi',
  'prep_minutes': 10,
  'slug': 'vegetable-khichdi'},
 {'base_servings': 4,
  'cook_minutes': 30,
  'dietary_tags': ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'nut_free'],
  'ingredients': [('Bottle gourd', '400', 'g'),
                  ('Dry dal', '200', 'g'),
                  ('Tomato', '150', 'g'),
                  ('Water', '800', 'ml'),
                  ('Oil', '10', 'ml')],
  'name': 'Lauki dal',
  'prep_minutes': 10,
  'slug': 'lauki-dal'},
 {'base_servings': 4,
  'cook_minutes': 20,
  'dietary_tags': ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'nut_free'],
  'ingredients': [('Okra', '500', 'g'), ('Onion', '150', 'g'), ('Tomato', '150', 'g'), ('Oil', '20', 'ml')],
  'name': 'Bhindi masala',
  'prep_minutes': 15,
  'slug': 'bhindi-masala'},
 {'base_servings': 4,
  'cook_minutes': 20,
  'dietary_tags': ['vegetarian', 'vegan', 'dairy_free', 'nut_free'],
  'ingredients': [('Whole-wheat flour', '320', 'g'), ('Water', '200', 'ml')],
  'name': 'Whole-wheat roti',
  'prep_minutes': 15,
  'slug': 'whole-wheat-roti'}]


def upgrade():
    recipes = sa.table('recipes', sa.column('id', sa.Integer), sa.column('slug', sa.String),
        sa.column('name', sa.String), sa.column('dietary_tags', sa.JSON), sa.column('base_servings', sa.Numeric),
        sa.column('prep_minutes', sa.Integer), sa.column('cook_minutes', sa.Integer))
    ingredients = sa.table('recipe_ingredients', sa.column('recipe_id', sa.Integer),
        sa.column('position', sa.Integer), sa.column('name', sa.String), sa.column('quantity', sa.Numeric), sa.column('unit', sa.String))
    for data in RECIPES:
        values = {key: value for key, value in data.items() if key != 'ingredients'}
        recipe_id = op.get_bind().scalar(insert(recipes).values(**values).on_conflict_do_nothing(index_elements=['slug']).returning(recipes.c.id))
        if recipe_id is not None:
            op.get_bind().execute(ingredients.insert(), [dict(recipe_id=recipe_id, position=i, name=name, quantity=quantity, unit=unit)
                for i, (name, quantity, unit) in enumerate(data['ingredients'])])


def downgrade():
    # Catalog data may now be referenced by saved meals. Preserve that history.
    pass
