"""Three-member submission fixture, only inside a newly isolated demo session."""
from datetime import datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.demo.seed import seed_session
from app.features.groceries.models import Purchase
from app.features.groceries.purchasing_schemas import PurchaseInput
from app.features.households.models import Diner
from app.features.meal_planning.schemas import MealInput
from app.features.meal_planning.service import write_meal
from app.features.recipes.catalog import recipe_collection
from app.features.recipes.schemas import MenuInput
from app.features.recipes.service import write_menu
from sqlalchemy import select


def seed_submission(db, now):
    house, owner, cook, friday, saturday = seed_session(db, now, diner_names=('Anita', 'Rahul', 'Meera'))
    house.name = 'Submission demo kitchen'
    today = now.astimezone(ZoneInfo(house.timezone)).date()
    rahul = db.scalar(select(Diner).where(Diner.household_id == house.id, Diner.name == 'Rahul'))
    # A normal dinner for two; no cooking is planned for today's lunch yet.
    for day in {today, friday}:
        write_meal(db, house.id, day, 'dinner', MealInput(absent_diner_ids=[rahul.id], serving_time=time(19)), owner)
    write_menu(db, house.id, today, 'lunch', MenuInput(recipe_ids=[]), cook)
    write_meal(db, house.id, saturday, 'dinner', MealInput(is_party=True, guest_count=3,
        serving_time=time(19), dietary_rule="Vegetarian only; Meera's birthday dinner",
        dietary_tags=['vegetarian']), owner)
    catalog = {r['slug']: r['id'] for r in recipe_collection(db)}
    write_menu(db, house.id, saturday, 'dinner', MenuInput(recipe_ids=[catalog['dal-tadka'], catalog['jeera-rice']]), cook)
    # Seed a proposal, never an approval or external purchase. Default zero
    # spending limits make this a pending household decision on every fresh run.
    payload = PurchaseInput(client_key=uuid4(), lines=[{'ingredient': 'dry dal', 'unit': 'g',
        'quantity': '300', 'actual_cost': '90',
        'expected_arrival': datetime.combine(saturday, time(17)).isoformat()}]).model_dump(mode='json')
    db.add(Purchase(household_id=house.id, client_key=payload['client_key'], payload=payload,
        amount=90, status='proposed', created_at=now))
    return house, owner, cook, friday, saturday
