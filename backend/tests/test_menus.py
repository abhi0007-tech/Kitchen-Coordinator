from datetime import datetime, timezone

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.main import app
from app.features.households.models import Household
from app.features.recipes.models import Recipe
from app.core.clock import current_time
from app.features.recipes.catalog import recipe_collection, seed_recipes

FRIDAY = "2026-12-04"
SATURDAY = "2026-12-05"


def base(client):
    return f"/api/households/{client.household_id}"


def meal_path(client, day=SATURDAY, slot="dinner"):
    return f"{base(client)}/meals/{day}/{slot}"


def read(client, day=SATURDAY, slot="dinner"):
    response = client.get(meal_path(client, day, slot))
    assert response.status_code == 200, response.text
    return response.json()


def collection(client):
    response = client.get(base(client) + "/recipes")
    assert response.status_code == 200
    return {recipe["slug"]: recipe for recipe in response.json()}


def plan(client, ids, day=SATURDAY, slot="dinner"):
    return client.put(meal_path(client, day, slot) + "/menu", json={"recipe_ids": ids})


def party(home, **changes):
    data = {"guest_count": 8, "is_party": True, "serving_time": "19:00", "dietary_rule": "Vegetarian"}
    response = home.put(meal_path(home), json={**data, **changes})
    assert response.status_code == 200, response.text
    return response.json()


def amounts(meal):
    return {ingredient["name"]: (ingredient["quantity"], ingredient["unit"])
            for recipe in meal["menu"] for ingredient in recipe["ingredients"]}


def starts(meal):
    return [datetime.fromisoformat(task["estimated_start"]).strftime("%H:%M") for task in meal["cooking_tasks"]]


def test_full_saturday_scaling_times_attendance_and_failed_validation(clients):
    home, cook = clients["household"], clients["cook"]
    recipes = collection(cook)
    ids = [recipes["dal-tadka"]["id"], recipes["jeera-rice"]["id"]]
    party(home)
    response = plan(cook, ids)
    assert response.status_code == 200, response.text
    for client in (home, cook):
        meal = read(client)
        assert meal["portions"] == 12
        assert [recipe["id"] for recipe in meal["menu"]] == ids
        assert amounts(meal)["Dry dal"] == ("600", "g")
        assert amounts(meal)["Uncooked rice"] == ("900", "g")
        assert amounts(meal)["Cumin"] == ("6", "g")
        assert starts(meal) == ["17:55", "18:35"]
        assert meal["cooking_tasks"][0]["estimated_finish"] == meal["cooking_tasks"][1]["estimated_start"]
    party(home, serving_time="19:30")
    assert starts(read(cook)) == ["18:25", "19:05"]
    party(home, guest_count=6, serving_time="19:30")
    for client in (home, cook):
        meal = read(client)
        assert meal["portions"] == 10
        assert [recipe["id"] for recipe in meal["menu"]] == ids
        assert amounts(meal)["Dry dal"] == ("500", "g")
        assert amounts(meal)["Uncooked rice"] == ("750", "g")
        assert amounts(meal)["Cumin"] == ("5", "g")
        assert amounts(meal)["Turmeric"] == ("1.25", "g")
    before = read(cook)
    response = plan(cook, [recipes["chicken-curry"]["id"]])
    assert response.status_code == 422
    assert "Chicken curry" in response.json()["detail"] and "Vegetarian" in response.json()["detail"]
    assert read(cook) == before
    assert read(home) == before
    assert collection(cook) == recipes


def test_friday_two_diners_and_advisory_weekly_target(clients):
    home, cook = clients["household"], clients["cook"]
    usual = read(home, FRIDAY)["usual_diners"]
    response = home.put(meal_path(home, FRIDAY), json={"absent_diner_ids": [person["id"] for person in usual[:2]], "serving_time": "19:00"})
    assert response.status_code == 200
    recipes = collection(cook)
    assert plan(cook, [recipes["chicken-curry"]["id"]], day=FRIDAY).status_code == 200
    assert read(home, FRIDAY)["portions"] == read(cook, FRIDAY)["portions"] == 2
    assert amounts(read(cook, FRIDAY))["Chicken"] == ("250", "g")
    assert read(home, FRIDAY, "breakfast")["portions"] == 4
    # Weekly non-vegetarian target is guidance, never a mandatory validation.
    assert plan(cook, [recipes["dal-tadka"]["id"]], day=FRIDAY).status_code == 200


def test_recurring_vegetarian_day_and_rule_change_flags_saved_dish(clients):
    home, cook = clients["household"], clients["cook"]
    recipes = collection(cook)
    chicken = recipes["chicken-curry"]["id"]
    response = plan(cook, [chicken], day="2026-12-08")
    assert response.status_code == 422 and "Tuesday" in response.json()["detail"]
    assert plan(cook, [chicken], day=FRIDAY).status_code == 200
    rule = {"description": "Friday vegetarian dinners", "category": "dietary", "strictness": "required", "schedule": "weekdays", "weekdays": [4], "meal_slots": ["dinner"], "required_tags": ["vegetarian"]}
    created = home.post(base(home) + "/rules", json=rule)
    assert created.status_code == 201
    for client in (home, cook):
        meal = read(client, FRIDAY)
        assert meal["needs_review"] and meal["menu"][0]["needs_review"]
        assert "Friday vegetarian" in meal["menu_conflicts"][0]["message"]
        assert meal["menu"][0]["id"] == chicken
    assert home.delete(f'{base(home)}/rules/{created.json()["id"]}').status_code == 204
    assert not read(cook, FRIDAY)["needs_review"]
    # A later one-off meal rule also flags the saved menu without erasing it.
    assert home.put(meal_path(home, FRIDAY), json={"dietary_rule": "Vegetarian"}).status_code == 200
    assert read(cook, FRIDAY)["menu"][0]["needs_review"]


def test_explicit_checks_unknown_required_rules_and_preferences(clients):
    home, cook = clients["household"], clients["cook"]
    recipes = collection(cook)
    party(home, dietary_rule="Family party", dietary_tags=["vegan"])
    response = plan(cook, [recipes["dal-tadka"]["id"]])
    assert response.status_code == 422 and "vegan" in response.json()["detail"]
    assert plan(cook, [recipes["jeera-rice"]["id"]]).status_code == 200
    unknown = {"description": "Traditional family restriction", "category": "dietary", "strictness": "required"}
    created = home.post(base(home) + "/rules", json=unknown)
    assert created.status_code == 201
    response = plan(cook, [recipes["jeera-rice"]["id"]])
    assert response.status_code == 422 and "explicit dietary check" in response.json()["detail"]
    assert read(cook)["needs_review"]
    # Preferred dietary rules remain advisory, like grocery preferences.
    assert home.put(f'{base(home)}/rules/{created.json()["id"]}', json={**unknown, "strictness": "preferred"}).status_code == 200
    assert not read(cook)["needs_review"]


def test_saved_order_is_editable_and_clear_is_supported(clients):
    cook = clients["cook"]
    recipes = collection(cook)
    assert clients["household"].put(meal_path(cook), json={"serving_time": "19:00"}).status_code == 200
    ids = [recipes["jeera-rice"]["id"], recipes["dal-tadka"]["id"]]
    assert plan(cook, ids).status_code == 200
    meal = read(cook)
    assert [recipe["id"] for recipe in meal["menu"]] == ids
    assert starts(meal) == ["17:55", "18:20"]
    assert plan(cook, []).status_code == 200
    assert read(cook)["menu"] == [] and read(cook)["schedule_status"] == "choose_dishes"


def test_missing_menu_time_skip_and_zero_diners(clients):
    home, cook = clients["household"], clients["cook"]
    assert read(cook)["schedule_status"] == "choose_dishes"
    recipe_id = collection(cook)["dal-tadka"]["id"]
    assert plan(cook, [recipe_id]).status_code == 200
    assert read(cook)['serving_time'] == '19:00:00' and read(cook)['cooking_tasks']
    party(home, skipped=True)
    for client in (home, cook):
        meal = read(client)
        assert meal["portions"] == 0 and meal["cooking_tasks"] == [] and meal["schedule_status"] == "skipped"
        assert meal["menu"][0]["id"] == recipe_id
    usual = read(home)["usual_diners"]
    assert home.put(meal_path(home), json={"absent_diner_ids": [person["id"] for person in usual], "serving_time": "19:00"}).status_code == 200
    assert read(cook)["schedule_status"] == "no_portions" and read(cook)["cooking_tasks"] == []


def test_schedule_dates_use_household_timezone_and_clock_override(clients, database):
    home, cook = clients["household"], clients["cook"]
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
    try:
        response = cook.get(base(cook) + "/schedule")
        assert response.status_code == 200
        data = response.json()
        assert data["timezone"] == "Asia/Kolkata" and data["today"] == SATURDAY
        assert [(day["date"], day["label"]) for day in data["days"]] == [(SATURDAY, "Today"), ("2026-12-06", "Tomorrow")]
        preview = cook.get(base(cook) + "/schedule?start_date=" + FRIDAY).json()
        assert preview["is_preview"] and preview["days"][0]["date"] == FRIDAY
        with Session(database, join_transaction_mode="create_savepoint") as db:
            db.get(Household, home.household_id).timezone = "America/Los_Angeles"
            db.commit()
        data = cook.get(base(cook) + "/schedule").json()
        assert data["today"] == FRIDAY
        assert [day["date"] for day in data["days"]] == [FRIDAY, SATURDAY]
    finally:
        app.dependency_overrides.pop(current_time, None)


def test_schedule_preview_matches_calendar_and_handles_previous_day_start(clients):
    home, cook = clients["household"], clients["cook"]
    recipe_id = collection(cook)["dal-tadka"]["id"]
    assert home.put(meal_path(home, slot="breakfast"), json={"serving_time": "00:15"}).status_code == 200
    assert plan(cook, [recipe_id], slot="breakfast").status_code == 200
    meal = read(home, slot="breakfast")
    assert meal["cooking_tasks"][0]["estimated_start"].startswith("2026-12-04T23:35")
    for client in (home, cook):
        data = client.get(base(client) + "/schedule?start_date=" + SATURDAY).json()
        assert data["days"][0]["meals"][0] == meal
        assert len(data["days"][0]["meals"]) == 3


def test_menu_permissions_unknown_recipes_and_duplicates(clients, database):
    home, cook, other = clients["household"], clients["cook"], clients["other"]
    recipe_id = collection(cook)["dal-tadka"]["id"]
    assert plan(home, [recipe_id]).status_code == 403
    for endpoint in ("/recipes", "/schedule", f"/meals/{SATURDAY}/dinner"):
        assert other.get(base(home) + endpoint).status_code == 404
    assert other.put(meal_path(home) + "/menu", json={"recipe_ids": [recipe_id]}).status_code == 404
    assert plan(cook, [999999]).status_code == 422
    assert plan(cook, [recipe_id, recipe_id]).status_code == 422
    assert plan(cook, [True]).status_code == 422
    assert cook.get(base(cook) + "/schedule?start_date=9999-12-31").status_code == 422
    with TestClient(app) as unsigned:
        assert unsigned.get(base(home) + "/recipes").status_code == 401
        assert unsigned.get(base(home) + "/schedule").status_code == 401
        assert unsigned.put(meal_path(home) + "/menu", json={"recipe_ids": [recipe_id]}).status_code == 401


def test_one_cook_never_overlaps_meals_and_window_does_not_change_estimates(clients):
    home, cook = clients["household"], clients["cook"]
    recipe_id = collection(cook)["dal-tadka"]["id"]
    for slot, serving in [("lunch", "18:50"), ("dinner", "19:00")]:
        assert home.put(meal_path(home, slot=slot), json={"serving_time": serving}).status_code == 200
        assert plan(cook, [recipe_id], slot=slot).status_code == 200
    lunch, dinner = read(cook, slot="lunch"), read(cook)
    assert lunch["cooking_tasks"][-1]["estimated_finish"] <= dinner["cooking_tasks"][0]["estimated_start"]
    assert lunch["schedule_note"]
    schedule = cook.get(base(cook) + "/schedule?start_date=" + SATURDAY).json()
    assert schedule["days"][0]["meals"][1] == lunch
    assert schedule["days"][0]["meals"][2] == dinner


def test_menu_replacement_rolls_back_on_database_error(clients, database):
    cook = clients["cook"]
    recipes = collection(cook)
    assert plan(cook, [recipes["dal-tadka"]["id"]]).status_code == 200
    before = read(cook)
    def fail_insert(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO meal_recipes"):
            raise OperationalError("test", {}, Exception("private error"))
    event.listen(database, "before_cursor_execute", fail_insert)
    try:
        response = plan(cook, [recipes["jeera-rice"]["id"]])
        assert response.status_code == 503 and "private error" not in response.text
    finally:
        event.remove(database, "before_cursor_execute", fail_insert)
    assert read(cook) == before


def test_recipe_seed_is_repeatable_and_does_not_mutate_bases(database):
    with Session(database, join_transaction_mode="create_savepoint") as db:
        before = recipe_collection(db)
        seed_recipes(db)
        seed_recipes(db)
        db.commit()
        assert recipe_collection(db) == before
        from app.features.recipes.catalog import SEED_RECIPES
        assert db.scalar(select(func.count()).select_from(Recipe)) == len(SEED_RECIPES)
        assert len(before) == 31
        assert sum('breakfast' in r['meal_slots'] for r in before) == 12
        assert len({r['slug'] for r in before}) == len(before)
        assert all(r['ingredients'] and r['total_minutes'] > 0 for r in before)
        assert all(Decimal(i['quantity']) > 0 for r in before for i in r['ingredients'])
        assert 'gluten_free' not in next(r for r in before if r['slug'] == 'aloo-paratha')['dietary_tags']
        assert 'dairy_free' not in next(r for r in before if r['slug'] == 'oats-porridge')['dietary_tags']
        dal = next(recipe for recipe in before if recipe["slug"] == "dal-tadka")
        rice = next(recipe for recipe in before if recipe["slug"] == "jeera-rice")
        assert dal["base_servings"] == "4" and dal["total_minutes"] == 40
        assert rice["total_minutes"] == 25


@pytest.mark.parametrize("base_servings", [0, -1])
def test_database_rejects_nonpositive_base_servings(database, base_servings):
    with Session(database, join_transaction_mode="create_savepoint") as db:
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(Recipe(slug="invalid", name="Invalid", dietary_tags=[], base_servings=base_servings, prep_minutes=1, cook_minutes=1))
            db.flush()
