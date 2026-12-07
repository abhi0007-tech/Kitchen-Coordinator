"""Explicit, idempotent local demo setup; never runs at app startup."""

from app.db import models  # Register all tables for CLI use.

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import password_hash
from app.db.session import engine
from app.features.households.models import Diner, Household, Membership, User
from app.features.meal_planning.models import FoodRule
from app.features.recipes.catalog import seed_recipes

DEMO_PASSWORD = "KitchenDemo!2026"


def seed_demo(db):
    seed_recipes(db)
    primary = db.scalar(select(User).where(User.email == "household@kitchen.demo"))
    if primary is None:
        home = Household(name="Anita's household")
        primary = User(name="Anita", email="household@kitchen.demo", password_hash=password_hash(DEMO_PASSWORD))
        cook = User(name="Priya", email="cook@kitchen.demo", password_hash=password_hash(DEMO_PASSWORD))
        db.add_all([home, primary, cook])
        db.flush()
        db.add_all([
            Membership(household_id=home.id, user_id=primary.id, role="household"),
            Membership(household_id=home.id, user_id=cook.id, role="cook"),
        ])
        db.add_all(Diner(household_id=home.id, name=name, meal_slots=["breakfast", "lunch", "dinner"])
                   for name in ["Anita", "Rahul", "Meera", "Arjun"])
        common = {"household_id": home.id, "schedule": "always", "weekdays": [], "meal_slots": ["breakfast", "lunch", "dinner"]}
        db.add_all([
            FoodRule(**common, description="Use organic vegetables", category="grocery", strictness="required"),
            FoodRule(**{**common, "meal_slots": ["breakfast"]}, description="Buy Amul milk when available", category="grocery", strictness="preferred"),
            FoodRule(**{**common, "meal_slots": ["dinner"]}, description="Aim for two non-vegetarian dinners per week", category="weekly_target", strictness="target", weekly_count=2),
            FoodRule(**{**common, "schedule": "weekdays", "weekdays": [1]}, description="Serve vegetarian meals every Tuesday", category="dietary", strictness="required"),
        ])
    else:
        home_id = db.scalar(select(Membership.household_id).where(Membership.user_id == primary.id, Membership.role == "household"))
        home = db.get(Household, home_id)
        if home is None:
            raise RuntimeError("Existing demo user has no household; refusing to overwrite data.")

    other = db.scalar(select(User).where(User.email == "other@kitchen.demo"))
    if other is None:
        other_home = Household(name="Dev's household")
        other = User(name="Dev", email="other@kitchen.demo", password_hash=password_hash(DEMO_PASSWORD))
        db.add_all([other_home, other])
        db.flush()
        db.add(Membership(household_id=other_home.id, user_id=other.id, role="household"))
        db.add(Diner(household_id=other_home.id, name="Dev", meal_slots=["breakfast", "lunch", "dinner"]))
    db.commit()
    return home.id


def main():
    with Session(engine) as db:
        household_id = seed_demo(db)
    print(f"Demo household ready (ID {household_id}). Existing preferences and calendar entries preserved.")
    print("Accounts: household@kitchen.demo, cook@kitchen.demo, other@kitchen.demo")
    print(f"Local demo password: {DEMO_PASSWORD}")
