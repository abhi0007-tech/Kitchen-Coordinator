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

INDIAN_RECIPES += [
    dict(slug='aloo-paratha', name='Aloo paratha', dietary_tags=['vegetarian', 'vegan', 'dairy_free', 'nut_free'], base_servings=4, prep_minutes=20, cook_minutes=20,
         ingredients=[('Whole-wheat flour', '320', 'g'), ('Potatoes', '400', 'g'), ('Oil', '20', 'ml'), ('Water', '200', 'ml')]),
    dict(slug='moong-dal-chilla', name='Moong dal chilla', dietary_tags=VEGAN, base_servings=4, prep_minutes=15, cook_minutes=20,
         ingredients=[('Soaked moong dal', '400', 'g'), ('Onion', '100', 'g'), ('Oil', '15', 'ml'), ('Water', '150', 'ml')]),
    dict(slug='vegetable-daliya', name='Vegetable daliya', dietary_tags=['vegetarian', 'vegan', 'dairy_free', 'nut_free'], base_servings=4, prep_minutes=10, cook_minutes=25,
         ingredients=[('Broken wheat', '240', 'g'), ('Carrot', '100', 'g'), ('Peas', '100', 'g'), ('Oil', '10', 'ml'), ('Water', '800', 'ml')]),
    dict(slug='paneer-bhurji', name='Paneer bhurji', dietary_tags=VEG, base_servings=4, prep_minutes=10, cook_minutes=15,
         ingredients=[('Paneer', '400', 'g'), ('Onion', '150', 'g'), ('Tomato', '150', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='vegetable-uttapam', name='Vegetable uttapam', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=20,
         ingredients=[('Idli batter', '600', 'g'), ('Onion', '100', 'g'), ('Tomato', '100', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='oats-porridge', name='Oats porridge with banana', dietary_tags=['vegetarian', 'nut_free'], base_servings=4, prep_minutes=5, cook_minutes=10,
         ingredients=[('Oats', '200', 'g'), ('Milk', '800', 'ml'), ('Banana', '400', 'g')]),
    dict(slug='methi-paratha', name='Methi paratha', dietary_tags=['vegetarian', 'vegan', 'dairy_free', 'nut_free'], base_servings=4, prep_minutes=15, cook_minutes=20,
         ingredients=[('Whole-wheat flour', '320', 'g'), ('Fenugreek leaves', '150', 'g'), ('Oil', '20', 'ml'), ('Water', '180', 'ml')]),
    dict(slug='rajma-masala', name='Rajma masala', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=30,
         ingredients=[('Cooked kidney beans', '600', 'g'), ('Onion', '150', 'g'), ('Tomato', '200', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='matar-paneer', name='Matar paneer', dietary_tags=VEG, base_servings=4, prep_minutes=10, cook_minutes=25,
         ingredients=[('Paneer', '300', 'g'), ('Peas', '200', 'g'), ('Tomato', '200', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='cabbage-peas', name='Cabbage and peas sabzi', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=20,
         ingredients=[('Cabbage', '500', 'g'), ('Peas', '150', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='tinda-masala', name='Tinda masala', dietary_tags=VEGAN, base_servings=4, prep_minutes=15, cook_minutes=25,
         ingredients=[('Apple gourd', '500', 'g'), ('Onion', '150', 'g'), ('Tomato', '150', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='vegetable-pulao', name='Vegetable pulao', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=25,
         ingredients=[('Uncooked rice', '300', 'g'), ('Carrot', '150', 'g'), ('Peas', '150', 'g'), ('Cumin', '2', 'g'), ('Oil', '15', 'ml'), ('Water', '600', 'ml')]),
    dict(slug='masoor-dal', name='Masoor dal', dietary_tags=VEGAN, base_servings=4, prep_minutes=10, cook_minutes=25,
         ingredients=[('Red lentils', '200', 'g'), ('Tomato', '150', 'g'), ('Turmeric', '0.5', 'g'), ('Oil', '10', 'ml'), ('Water', '800', 'ml')]),
    dict(slug='cucumber-raita', name='Cucumber raita', dietary_tags=VEG, base_servings=4, prep_minutes=10, cook_minutes=0,
         ingredients=[('Yogurt', '400', 'g'), ('Cucumber', '250', 'g'), ('Cumin', '1', 'g')]),
    dict(slug='egg-curry', name='Egg curry', dietary_tags=['non_vegetarian', 'gluten_free', 'dairy_free', 'nut_free'], base_servings=4, prep_minutes=10, cook_minutes=25,
         ingredients=[('Eggs', '8', 'count'), ('Onion', '150', 'g'), ('Tomato', '200', 'g'), ('Oil', '15', 'ml')]),
    dict(slug='chicken-pulao', name='Chicken pulao', dietary_tags=['non_vegetarian', 'gluten_free', 'dairy_free', 'nut_free'], base_servings=4, prep_minutes=15, cook_minutes=35,
         ingredients=[('Chicken', '500', 'g'), ('Uncooked rice', '300', 'g'), ('Onion', '150', 'g'), ('Oil', '20', 'ml'), ('Water', '600', 'ml')]),
]

BREAKFAST = {'vegetable-poha', 'vegetable-upma', 'besan-chilla', 'idli-sambar', 'egg-bhurji',
             'aloo-paratha', 'moong-dal-chilla', 'vegetable-daliya', 'paneer-bhurji',
             'vegetable-uttapam', 'oats-porridge', 'methi-paratha'}
MULTI_SLOT = {'paneer-bhurji', 'aloo-paratha', 'methi-paratha'}
SEASONAL = {'aloo-gobi': ['winter'], 'palak-paneer': ['winter'], 'vegetable-poha': ['winter'],
            'vegetable-upma': ['winter'], 'vegetable-khichdi': ['winter', 'monsoon'],
            'lauki-dal': ['summer', 'monsoon'], 'bhindi-masala': ['summer', 'monsoon']}
SEASONAL.update({'methi-paratha': ['winter'], 'matar-paneer': ['winter'],
                 'vegetable-daliya': ['winter'], 'cabbage-peas': ['winter'],
                 'tinda-masala': ['summer'], 'cucumber-raita': ['summer']})


def planning_hints(slug):
    return {'meal_slots': ['breakfast', 'lunch', 'dinner'] if slug in MULTI_SLOT else ['breakfast'] if slug in BREAKFAST else ['lunch', 'dinner'],
            'dish_role': 'accompaniment' if slug in {'jeera-rice', 'whole-wheat-roti', 'cucumber-raita'} else 'main',
            'season_hints': SEASONAL.get(slug, ['all_year']),
            'region_hint': 'South India' if slug == 'idli-sambar' else 'Across India'}
