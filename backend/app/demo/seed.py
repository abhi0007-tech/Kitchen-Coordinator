"""Seed only the newly created isolated demo household."""
import secrets
from datetime import datetime, timedelta, time
from uuid import uuid4
from zoneinfo import ZoneInfo
from app.core.auth import password_hash
from app.features.households.models import Diner, Household, Membership, User
from app.features.groceries.models import ExternalOrderLine
from app.features.meal_planning.models import FoodRule
from app.features.pantry.models import PantryBalance
from app.features.meal_planning.service import write_meal
from app.features.recipes.service import write_menu
from app.features.recipes.catalog import seed_recipes, recipe_collection
from app.features.meal_planning.schemas import MealInput
from app.features.recipes.schemas import MenuInput

def seed_session(db, now, *, diner_names=('Anita', 'Rahul', 'Meera', 'Arjun')):
    """Called once per new capability, in the same transaction as its login."""
    seed_recipes(db)
    suffix = uuid4().hex
    house = Household(name="Anita's demo kitchen", timezone='Asia/Kolkata')
    # Unknown random passwords; these identities are accessible only by capability.
    encoded = password_hash(secrets.token_urlsafe(48))
    owner = User(name='Anita', email=f'owner-{suffix}@demo.invalid', password_hash=encoded)
    cook = User(name='Priya', email=f'cook-{suffix}@demo.invalid', password_hash=encoded)
    db.add_all([house, owner, cook]); db.flush()
    db.add_all([Membership(household_id=house.id, user_id=owner.id, role='household'),
                Membership(household_id=house.id, user_id=cook.id, role='cook')])
    diners = [Diner(household_id=house.id, name=name, meal_slots=['breakfast', 'lunch', 'dinner'])
              for name in diner_names]
    db.add_all(diners); db.flush()
    today = now.astimezone(ZoneInfo(house.timezone)).date()
    friday = today + timedelta(days=(4 - today.weekday()) % 7)
    saturday = friday + timedelta(days=1)
    write_meal(db, house.id, friday, 'dinner', MealInput(
        absent_diner_ids=[diners[0].id, diners[1].id], serving_time=time(19)), owner)
    catalog = {r['slug']: r['id'] for r in recipe_collection(db)}
    write_menu(db, house.id, friday, 'dinner', MenuInput(recipe_ids=[catalog['jeera-rice']]), cook)
    write_meal(db, house.id, saturday, 'dinner', MealInput(), owner)
    # Real, editable first-screen meals in this new demo household only. None
    # uses rice, so earlier demand cannot change the Friday/Saturday rice tour.
    # When today is Friday, preserve its existing two-diner rice dinner.
    for slot, hour, dishes in [
        ('breakfast', 8, ['besan-chilla']),
        ('lunch', 13, ['chana-masala', 'whole-wheat-roti']),
        ('dinner', 19, ['palak-paneer', 'whole-wheat-roti']),
    ]:
        if today == friday and slot == 'dinner':
            continue
        write_meal(db, house.id, today, slot, MealInput(serving_time=time(hour)), owner)
        write_menu(db, house.id, today, slot, MenuInput(recipe_ids=[catalog[slug] for slug in dishes]), cook)
    common = dict(household_id=house.id, schedule='always', weekdays=[], meal_slots=['breakfast', 'lunch', 'dinner'])
    db.add_all([
        FoodRule(**common, description='Use organic vegetables', category='grocery', strictness='required'),
        FoodRule(**{**common, 'schedule': 'weekdays', 'weekdays': [1]}, description='Vegetarian Tuesdays',
                 category='dietary', strictness='required', required_tags=['vegetarian']),
    ])
    for name, unit, quantity in [('uncooked rice', 'g', 500), ('dry dal', 'g', 0), ('cumin', 'g', 10),
                                  ('water', 'ml', 10000), ('oil', 'ml', 500), ('ghee', 'g', 100), ('turmeric', 'g', 20)]:
        db.add(PantryBalance(household_id=house.id, ingredient_key=name, unit=unit,
                            state='confirmed', quantity=quantity, checked_at=now))
    db.add(ExternalOrderLine(household_id=house.id, client_key=str(uuid4()), ingredient_key='uncooked rice',
                            unit='g', outstanding_quantity=300, ordered_quantity=300, actual_cost=None,
                            expected_arrival=datetime.combine(saturday, time(17), ZoneInfo(house.timezone)), status='outstanding'))
    return house, owner, cook, friday, saturday


