from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.features.households.models import Membership, Household
from app.features.groceries.models import ExternalOrderLine
from app.features.groceries.service import order_values
from app.features.groceries.schemas import OrderInput
from app.core.clock import current_time

FRIDAY, SATURDAY = "2026-12-04", "2026-12-05"


def base(client):
    return f"/api/households/{client.household_id}"


def meal_path(client, day=SATURDAY, slot="dinner"):
    return f"{base(client)}/meals/{day}/{slot}"


def groceries(client, focus=False):
    endpoint = meal_path(client) + "/ingredients" if focus else base(client) + "/groceries"
    response = client.get(endpoint, params={"start": FRIDAY, "end": SATURDAY})
    assert response.status_code == 200, response.text
    return response.json()


def item(data, name, unit="g"):
    return next(row for row in data["items"] if row["ingredient_key"] == name and row["unit"] == unit)


def pantry(client, name="rice", quantity="500", unit="g", state="confirmed"):
    response = client.put(base(client) + "/pantry", json={"ingredient": name, "quantity": quantity, "unit": unit, "state": state})
    assert response.status_code == 200, response.text
    return response.json()


def order_data(**changes):
    return {"client_key": str(uuid4()), "ingredient": "rice", "outstanding_quantity": "300", "unit": "g",
            "expected_arrival": "2026-12-05T17:00", "status": "outstanding", **changes}


def order(client, data=None):
    """Seed a historical Phase 4 order. New purchases use the Phase 5 API.

    Keep these allocation/legacy correction cases without allowing the old
    unpriced endpoint to bypass the new production spending checks.
    """
    data = data or order_data()
    with Session(client.test_connection, join_transaction_mode='create_savepoint') as db:
        existing = db.query(ExternalOrderLine).filter_by(household_id=client.household_id, client_key=data['client_key']).first()
        if existing:
            return next(row for row in client.get(base(client) + '/orders').json() if row['id'] == existing.id)
        values = order_values(OrderInput(**data), db.get(Household, client.household_id))
        row = ExternalOrderLine(household_id=client.household_id, client_key=data['client_key'],
                                ordered_quantity=values['outstanding_quantity'], **values)
        db.add(row); db.flush(); row_id = row.id; db.commit()
    return next(row for row in client.get(base(client) + '/orders').json() if row['id'] == row_id)


@pytest.fixture
def demo(clients):
    home, cook = clients["household"], clients["cook"]
    recipes = {row["slug"]: row["id"] for row in cook.get(base(cook) + "/recipes").json()}
    usual = home.get(meal_path(home, FRIDAY)).json()["usual_diners"]
    assert home.put(meal_path(home, FRIDAY), json={"absent_diner_ids": [row["id"] for row in usual[:2]], "serving_time": "19:00"}).status_code == 200
    assert home.put(meal_path(home), json={"guest_count": 8, "is_party": True, "serving_time": "19:00", "dietary_rule": "Vegetarian"}).status_code == 200
    for day, ids in [(FRIDAY, [recipes["jeera-rice"]]), (SATURDAY, [recipes["dal-tadka"], recipes["jeera-rice"]])]:
        response = cook.put(meal_path(cook, day) + "/menu", json={"recipe_ids": ids})
        assert response.status_code == 200, response.text
    return home, cook, clients["other"]


def test_friday_saturday_stock_order_eta_attendance_full_flow(demo):
    home, cook, _ = demo
    balance = pantry(cook)
    assert pantry(cook)["id"] == balance["id"]
    rice = item(groceries(cook), "uncooked rice")
    assert (rice["total_needed"], rice["stock_covered"], rice["remaining_to_buy"]) == ("1050", "500", "550")
    assert [(row["needed"], row["stock_covered"], row["remaining_to_buy"]) for row in rice["allocations"]] == [("150", "150", "0"), ("900", "350", "550")]
    saturday = item(groceries(cook, focus=True), "uncooked rice")
    assert saturday["total_needed"] == "900" and saturday["stock_covered"] == "350" and saturday["remaining_to_buy"] == "550"
    assert saturday["pantry"]["quantity"] == "500"
    incoming = order(cook)
    plan = groceries(cook)
    assert item(plan, "uncooked rice")["remaining_to_buy"] == "250"
    assert plan["orders"][0]["allocated_quantity"] == "300"
    response = cook.put(f'{base(cook)}/orders/{incoming["id"]}', json=order_data(expected_arrival="2026-12-05T18:45"))
    assert response.status_code == 200
    plan = groceries(cook)
    assert item(plan, "uncooked rice")["remaining_to_buy"] == "550"
    assert plan["orders"][0]["timing_status"] == "late"
    assert plan["orders"][0]["outstanding_quantity"] == "300" and plan["orders"][0]["allocated_quantity"] == "0"
    assert cook.put(f'{base(cook)}/orders/{incoming["id"]}', json=order_data()).status_code == 200
    assert home.put(meal_path(home), json={"guest_count": 6, "is_party": True, "serving_time": "19:00", "dietary_rule": "Vegetarian"}).status_code == 200
    assert item(groceries(home), "uncooked rice")["total_needed"] == "900"
    assert item(groceries(home), "uncooked rice")["remaining_to_buy"] == "100"
    assert item(groceries(cook, focus=True), "uncooked rice")["total_needed"] == "750"
    assert groceries(home) == groceries(cook)


def test_zero_unknown_cumin_and_reads_do_not_deduct_physical_inputs(demo):
    home, cook, _ = demo
    pantry(cook, name="dal", quantity="0")
    dal = item(groceries(cook, focus=True), "dry dal")
    assert not dal["needs_check"] and not dal["provisional"] and dal["remaining_to_buy"] == "600"
    cumin = item(groceries(cook, focus=True), "cumin")
    assert cumin["needs_check"] and cumin["provisional"] and cumin["remaining_to_buy"] == "6"
    pantry(cook, name="cumin", quantity="10")
    cumin = item(groceries(cook, focus=True), "cumin")
    assert cumin["stock_covered"] == "6" and cumin["remaining_to_buy"] == "0"
    pantry(cook)
    order(cook)
    before_pantry = cook.get(base(cook) + "/pantry").json()
    before_orders = cook.get(base(cook) + "/orders").json()
    before = groceries(cook)
    for _ in range(3):
        assert groceries(cook) == before
        assert groceries(home) == before
        groceries(cook, focus=True)
    assert cook.get(base(cook) + "/pantry").json() == before_pantry
    assert cook.get(base(cook) + "/orders").json() == before_orders
    pantry(cook)
    after = groceries(cook)
    assert item(after, "uncooked rice")["remaining_to_buy"] == "250"
    assert len(after["orders"]) == 1
    assert next(row for row in cook.get(base(cook) + "/pantry").json() if row["ingredient_key"] == "cumin")["quantity"] == "10"
    assert next(row for row in cook.get(base(cook) + "/pantry").json() if row["ingredient_key"] == "uncooked rice")["quantity"] == "500"


def test_compatible_units_replace_one_balance_and_incompatible_units_stay_separate(demo):
    _, cook, _ = demo
    first = pantry(cook, quantity="0.5", unit="kg")
    assert first["quantity"] == "500" and first["unit"] == "g"
    assert pantry(cook, name="  Uncooked RICE  ")["id"] == first["id"]
    assert len(cook.get(base(cook) + "/pantry").json()) == 1
    pantry(cook, name="rice", quantity="2", unit="cups")
    incoming = order(cook, order_data(unit="ml"))
    plan = groceries(cook)
    rice = item(plan, "uncooked rice")
    assert rice["unit_review"] and rice["remaining_to_buy"] == "550" and rice["orders_covered"] == "0"
    assert next(row for row in plan["orders"] if row["id"] == incoming["id"])["timing_status"] == "unit_review"
    assert len(cook.get(base(cook) + "/pantry").json()) == 2


def test_incoming_allocates_once_by_deadline_and_cancelled_unknown_eta_do_not_cover(demo):
    _, cook, _ = demo
    pantry(cook, quantity="0")
    incoming = order(cook, order_data(outstanding_quantity="300", expected_arrival="2026-12-04T17:00"))
    plan = groceries(cook)
    rice = item(plan, "uncooked rice")
    assert [(row["orders_covered"], row["remaining_to_buy"]) for row in rice["allocations"]] == [("150", "0"), ("150", "750")]
    assert plan["orders"][0]["allocated_quantity"] == "300"
    cancelled = cook.put(f'{base(cook)}/orders/{incoming["id"]}', json=order_data(status="cancelled"))
    assert cancelled.status_code == 200
    assert cancelled.json()['outstanding_quantity'] == '0' and cancelled.json()['cancelled_quantity'] == '300'
    assert item(groceries(cook), "uncooked rice")["orders_covered"] == "0"
    # A cancelled delivery remains in history; a distinct unknown-ETA supply
    # must not silently resurrect that cancelled quantity.
    unknown = order(cook, order_data(expected_arrival=None))
    plan = groceries(cook)
    assert item(plan, "uncooked rice")["remaining_to_buy"] == "1050"
    assert next(row for row in plan['orders'] if row['id'] == unknown['id'])['timing_status'] == 'eta_unknown'


def test_deadline_uses_dish_start_time_and_omitted_time_preserves_saved_deadline(demo):
    home, cook, _ = demo
    pantry(cook)
    incoming = order(cook, order_data(expected_arrival="2026-12-05T18:35"))
    assert item(groceries(cook), "uncooked rice")["remaining_to_buy"] == "250"
    assert home.put(meal_path(home), json={"guest_count": 8, "serving_time": "18:30"}).status_code == 200
    assert item(groceries(cook), "uncooked rice")["remaining_to_buy"] == "550"
    assert home.put(meal_path(home), json={"guest_count": 8}).status_code == 200
    plan = groceries(cook, focus=True)
    rice = item(plan, "uncooked rice")
    assert not rice['missing_time'] and rice['orders_covered'] == '0'
    assert home.get(meal_path(home)).json()['serving_time'] == '18:30:00'
    assert rice['allocations'][0]['delivery_coverage_confirmed']
    assert plan['orders'][0]['timing_status'] == 'late'


def test_repeated_ingredients_keep_dishes_deadlines_and_grocery_preferences(demo):
    home, cook, _ = demo
    data = {"description": "Buy Brand X rice when available", "category": "grocery", "strictness": "preferred", "meal_slots": ["dinner"]}
    assert home.post(base(home) + "/rules", json=data).status_code == 201
    water = item(groceries(cook, focus=True), "water", unit="ml")
    assert water["total_needed"] == "4200" and len(water["allocations"]) == 2
    assert [row["recipe_name"] for row in water["allocations"]] == ["Dal tadka", "Jeera rice"]
    assert [datetime.fromisoformat(row["deadline"]).strftime("%H:%M") for row in water["allocations"]] == ["17:55", "18:35"]
    rice = item(groceries(cook), "uncooked rice")
    assert sum(rule["description"] == data["description"] for rule in rice["grocery_choices"]) == 1
    assert any(rule["strictness"] == "required" for rule in rice["grocery_choices"])
    friday_only = {**data, "description": "Friday grocery choice", "schedule": "date", "applies_on": FRIDAY}
    response = home.post(base(home) + "/rules", json=friday_only)
    assert response.status_code == 201
    assert any(rule["description"] == friday_only["description"] for rule in item(groceries(cook), "uncooked rice")["grocery_choices"])
    assert not any(rule["description"] == friday_only["description"] for rule in item(groceries(cook, focus=True), "uncooked rice")["grocery_choices"])
    # Removing Saturday's rice menu immediately reduces demand without stock edits.
    recipes = cook.get(base(cook) + "/recipes").json()
    dal_id = next(row["id"] for row in recipes if row["slug"] == "dal-tadka")
    assert cook.put(meal_path(cook) + "/menu", json={"recipe_ids": [dal_id]}).status_code == 200
    assert item(groceries(cook), "uncooked rice")["total_needed"] == "150"


def test_skip_adds_no_demand_or_allocations(demo):
    home, cook, _ = demo
    assert home.put(meal_path(home), json={"skipped": True}).status_code == 200
    plan = groceries(cook, focus=True)
    assert plan["items"] == [] and plan["meal"]["skipped"]
    combined = groceries(cook)
    assert item(combined, "uncooked rice")["total_needed"] == "150"
    assert not any(row["ingredient_key"] == "dry dal" for row in combined["items"])


def test_order_retry_and_corrections_never_add_the_same_line_twice(demo):
    _, cook, _ = demo
    data = order_data()
    first = order(cook, data)
    assert order(cook, data)["id"] == first["id"]
    assert len(cook.get(base(cook) + "/orders").json()) == 1
    assert cook.post(base(cook) + "/orders", json={**data, "outstanding_quantity": "400"}).status_code == 409
    response = cook.put(f'{base(cook)}/orders/{first["id"]}', json={**data, "outstanding_quantity": "0.25", "unit": "kg"})
    assert response.status_code == 200 and response.json()["outstanding_quantity"] == "250"
    assert response.json()["id"] == first["id"]


def test_needs_check_clears_confirmed_quantity_preserves_last_confirmation_and_fractions(demo):
    _, cook, _ = demo
    initial = pantry(cook, name="cumin", quantity="0.000000001", unit="mg")
    assert initial["quantity"] == "0.000000000001"
    changed = pantry(cook, name="cumin", quantity=None, state="needs_check")
    assert changed["quantity"] is None and changed["checked_at"] == initial["checked_at"]
    assert item(groceries(cook), "cumin")["needs_check"]
    pantry(cook, name="cumin", quantity="0")
    assert not item(groceries(cook), "cumin")["needs_check"]


@pytest.mark.parametrize("changes", [
    {"quantity": None}, {"quantity": "-1"}, {"quantity": "NaN"}, {"quantity": True},
    {"state": "needs_check", "quantity": "0"}, {"unit": ""}, {"ingredient": " "},
])
def test_invalid_pantry_inputs_are_rejected(clients, changes):
    cook = clients["cook"]
    data = {"ingredient": "rice", "quantity": "500", "unit": "g", "state": "confirmed"}
    assert cook.put(base(cook) + "/pantry", json={**data, **changes}).status_code == 422


def test_household_permissions_and_isolation_include_foreign_record_ids(demo, database):
    home, cook, other = demo
    pantry(cook)
    incoming = order(cook)
    assert groceries(home) == groceries(cook)
    assert home.put(base(home) + "/pantry", json={"ingredient": "rice", "unit": "g", "state": "confirmed", "quantity": "5"}).status_code == 403
    assert home.post(base(home) + "/orders", json=order_data()).status_code == 403
    for suffix in ("/pantry", "/orders", "/groceries", f"/meals/{SATURDAY}/dinner/ingredients"):
        assert other.get(base(home) + suffix).status_code == 404
    assert other.put(base(home) + "/pantry", json={"ingredient": "rice", "unit": "g", "state": "confirmed", "quantity": "5"}).status_code == 404
    assert other.post(base(home) + "/orders", json=order_data()).status_code == 404
    assert other.put(f'{base(home)}/orders/{incoming["id"]}', json=order_data()).status_code == 404
    with Session(database, join_transaction_mode="create_savepoint") as db:
        # An assigned cook in another household still cannot address this line.
        me = other.get("/api/auth/me").json()
        db.get(Membership, (other.household_id, me["id"])).role = "cook"
        db.commit()
    assert other.put(f'{base(other)}/orders/{incoming["id"]}', json=order_data()).status_code == 404
    assert other.get(base(other) + "/pantry").json() == []
    assert other.get(base(other) + "/orders").json() == []


def test_defaults_use_household_clock_and_planning_window_is_validated(demo):
    _, cook, _ = demo
    app.dependency_overrides[current_time] = lambda: datetime(2026, 12, 3, 20, tzinfo=timezone.utc)
    try:
        response = cook.get(base(cook) + "/groceries")
        assert response.status_code == 200
        assert (response.json()["start"], response.json()["end"]) == (FRIDAY, SATURDAY)
        assert cook.get(base(cook) + "/groceries?start=2026-12-05&end=2026-12-04").status_code == 422
        assert cook.get(base(cook) + "/groceries?start=2026-12-01&end=2027-01-31").status_code == 422
        assert cook.get(meal_path(cook) + "/ingredients?start=2026-12-06&end=2026-12-07").status_code == 422
        assert cook.post(base(cook) + "/orders", json=order_data(status="delivered")).status_code == 422
        assert cook.post(base(cook) + "/orders", json=order_data(expected_arrival="invalid")).status_code == 422
    finally:
        app.dependency_overrides.pop(current_time, None)


def test_new_endpoints_require_sign_in(database):
    with TestClient(app) as unsigned:
        for endpoint in ("/pantry", "/orders", "/groceries", f"/meals/{SATURDAY}/dinner/ingredients"):
            assert unsigned.get("/api/households/1" + endpoint).status_code == 401
        assert unsigned.post("/api/households/1/orders", json=order_data()).status_code == 401
        assert unsigned.put("/api/households/1/pantry", json={"ingredient": "rice", "unit": "g", "state": "confirmed", "quantity": "5"}).status_code == 401
