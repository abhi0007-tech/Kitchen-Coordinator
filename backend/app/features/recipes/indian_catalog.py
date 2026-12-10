"""Small, editable Indian recipe collection and culinary planning hints.

Season hints are an approximate regional guide, not live market availability.
The recipe quantities remain the source for all server-side calculations.
"""

VEGAN = ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'nut_free']
VEG = ['vegetarian', 'gluten_free', 'nut_free']

INDIAN_RECIPES = [
    dict(slug='vegetable-poha', name='Vegetable poha', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=15,
         ingredients=[('Flattened rice', '240', 'g'), ('Peas', '100', 'g'), ('Onion', '100', 'g'), ('Oil', '10', 'ml')]),
    dict(slug='vegetable-upma', name='Vegetable upma', dietary_tags=['vegetarian', 'vegan', 'dairy_free', 'nut_free'], base_servings=4, prep_minutes=10, cook_minutes=20,
         ingredients=[('Semolina', '240', 'g'), ('Carrot', '100', 'g'), ('Peas', '100', 'g'), ('Oil', '10', 'ml'), ('Water', '600', 'ml')]),
    dict(slug='besan-chilla', name='Besan chilla', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=20,
         ingredients=[('Gram flour', '240', 'g'), ('Onion', '100', 'g'), ('Tomato', '100', 'g'), ('Oil', '15', 'ml'), ('Water', '300', 'ml')]),
    dict(slug='idli-sambar', name='Idli with vegetable sambar', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=30,
         ingredients=[('Idli batter', '600', 'g'), ('Dry dal', '100', 'g'), ('Carrot', '100', 'g'), ('Tomato', '100', 'g'), ('Water', '700', 'ml')]),
    dict(slug='palak-paneer', name='Palak paneer', dietary_tags=VEG, base_servings=4, prep_minutes=15, cook_minutes=25,
         ingredients=[('Spinach', '500', 'g'), ('Paneer', '300', 'g'), ('Onion', '100', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='chana-masala', name='Chana masala', dietary_tags=VEGAN, base_servings=4, prep_minutes=15, cook_minutes=40,
         ingredients=[('Cooked chickpeas', '600', 'g'), ('Tomato', '200', 'g'), ('Onion', '150', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='vegetable-khichdi', name='Vegetable khichdi', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=30,
         ingredients=[('Uncooked rice', '200', 'g'), ('Dry dal', '120', 'g'), ('Carrot', '150', 'g'), ('Peas', '100', 'g'), ('Water', '1000', 'ml')]),
    dict(slug='lauki-dal', name='Lauki dal', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=30,
         ingredients=[('Bottle gourd', '400', 'g'), ('Dry dal', '200', 'g'), ('Tomato', '150', 'g'), ('Water', '800', 'ml'), ('Oil', '10', 'ml')]),
    dict(slug='bhindi-masala', name='Bhindi masala', dietary_tags=VEGAN, base_servings=4, prep_minutes=15, cook_minutes=20,
         ingredients=[('Okra', '500', 'g'), ('Onion', '150', 'g'), ('Tomato', '150', 'g'), ('Oil', '20', 'ml')]),
    dict(slug='whole-wheat-roti', name='Whole-wheat roti', dietary_tags=['vegetarian', 'vegan', 'dairy_free', 'nut_free'], base_servings=4, prep_minutes=15, cook_minutes=20,
         ingredients=[('Whole-wheat flour', '320', 'g'), ('Water', '200', 'ml')]),
]

BREAKFAST = {'vegetable-poha', 'vegetable-upma', 'besan-chilla', 'idli-sambar', 'egg-bhurji'}
SEASONAL = {'aloo-gobi': ['winter'], 'palak-paneer': ['winter'], 'vegetable-poha': ['winter'],
            'vegetable-upma': ['winter'], 'vegetable-khichdi': ['winter', 'monsoon'],
            'lauki-dal': ['summer', 'monsoon'], 'bhindi-masala': ['summer', 'monsoon']}


def planning_hints(slug):
    return {'meal_slots': ['breakfast'] if slug in BREAKFAST else ['lunch', 'dinner'],
            'season_hints': SEASONAL.get(slug, ['all_year']),
            'region_hint': 'South India' if slug == 'idli-sambar' else 'Across India'}
