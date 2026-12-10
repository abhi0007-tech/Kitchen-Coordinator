import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.auth import COOKIE
from app.main import app
from app.features.households.models import Diner
from app.features.meal_planning.models import MealEntry

FRIDAY = "2026-12-04"
SATURDAY = "2026-12-05"


def path(client, day=FRIDAY, slot="dinner", household_id=None):
    return f"/api/households/{household_id or client.household_id}/meals/{day}/{slot}"


def get_meal(client, day=FRIDAY, slot="dinner"):
    response = client.get(path(client, day, slot))
    assert response.status_code == 200, response.text
    return response.json()


def rules_path(client):
    return f"/api/households/{client.household_id}/rules"


def test_friday_absences_are_meal_specific_and_subtracted_once(clients):
    home, cook = clients["household"], clients["cook"]
    original = get_meal(home)
    assert len(original["usual_diners"]) == 4
    assert all(person["name"] != "Priya" for person in original["usual_diners"])
    ids = [person["id"] for person in original["usual_diners"][:2]]
    response = home.put(path(home), json={"absent_diner_ids": [*ids, ids[0]]})
    assert response.status_code == 200
    assert response.json()["portions"] == 2
    assert response.json()["absent_diner_ids"] == sorted(ids)
    assert get_meal(cook)["portions"] == 2
    for slot in ["breakfast", "lunch"]:
        assert get_meal(home, slot=slot)["portions"] == 4
        assert get_meal(cook, slot=slot)["portions"] == 4


def test_saturday_party_is_one_meal_and_guest_edits_replace(clients, database):
    home, cook = clients["household"], clients["cook"]
    data = {"is_party": True, "serving_time": "19:00", "dietary_rule": "Vegetarian", "guest_count": 8}
    response = home.put(path(home, SATURDAY), json=data)
    assert response.status_code == 200
    meal_id = response.json()["id"]
    for client in [home, cook]:
        meal = get_meal(client, SATURDAY)
        assert meal["portions"] == 12
        assert meal["serving_time"] == "19:00:00"
        assert meal["dietary_rule"] == "Vegetarian"
        assert meal["is_party"] is True
    response = home.put(path(home, SATURDAY), json={**data, "guest_count": 6})
    assert response.status_code == 200
    assert response.json()["id"] == meal_id
    for client in [home, cook]:
        assert get_meal(client, SATURDAY)["portions"] == 10
        calendar = client.get(f"/api/households/{client.household_id}/meals?start={SATURDAY}&end={SATURDAY}").json()
        assert len(calendar) == 3
        assert sum(meal["slot"] == "dinner" for meal in calendar) == 1
    with Session(database, join_transaction_mode="create_savepoint") as db:
        assert db.scalar(select(func.count()).select_from(MealEntry).where(MealEntry.household_id == home.household_id)) == 1


def test_skip_and_reopen_preserves_editable_plan(clients):
    home, cook = clients["household"], clients["cook"]
    data = {"skipped": True, "guest_count": 8}
    assert home.put(path(home, slot="lunch"), json=data).status_code == 200
    skipped = get_meal(cook, slot="lunch")
    assert skipped["skipped"] is True and skipped["portions"] == 0
    assert home.put(path(home, slot="lunch"), json={**data, "skipped": False, "guest_count": 1}).json()["portions"] == 5


@pytest.mark.parametrize("guests", [-1, 1.5, "2", True, None, 2147483648])
def test_guest_count_requires_non_negative_integer(clients, guests):
    home = clients["household"]
    assert home.put(path(home), json={"guest_count": guests}).status_code == 422
    assert get_meal(home)["id"] is None


def test_foreign_diners_and_cook_account_are_not_diners(clients):
    home, other = clients["household"], clients["other"]
    foreign_id = get_meal(other)["usual_diners"][0]["id"]
    assert home.put(path(home), json={"absent_diner_ids": [foreign_id]}).status_code == 422
    assert home.put(path(home), json={"absent_diner_ids": [999999]}).status_code == 422
    assert get_meal(home)["portions"] == 4


def test_portions_use_usual_diners_for_the_selected_slot(clients, database):
    home = clients["household"]
    diner_id = get_meal(home)["usual_diners"][-1]["id"]
    with Session(database, join_transaction_mode="create_savepoint") as db:
        diner = db.get(Diner, diner_id)
        diner.meal_slots = ["lunch", "dinner"]
        db.commit()
    assert get_meal(home, slot="breakfast")["portions"] == 3
    assert get_meal(home, slot="dinner")["portions"] == 4
    assert home.put(path(home, slot="breakfast"), json={"absent_diner_ids": [diner_id]}).status_code == 422


def test_other_household_cannot_read_write_or_address_foreign_rules(clients):
    home, other = clients["household"], clients["other"]
    preference = home.get(rules_path(home)).json()[0]
    payload = {key: value for key, value in preference.items() if key not in {"id", "household_id"}}
    foreign = path(home)
    assert other.get(foreign).status_code == 404
    assert other.put(foreign, json={"guest_count": 10}).status_code == 404
    assert other.get(f"/api/households/{home.household_id}/meals?start={FRIDAY}&end={SATURDAY}").status_code == 404
    assert other.get(rules_path(home)).status_code == 404
    assert other.post(rules_path(home), json=payload).status_code == 404
    assert other.put(f"{rules_path(home)}/{preference['id']}", json=payload).status_code == 404
    assert other.delete(f"{rules_path(home)}/{preference['id']}").status_code == 404
    # Even with an authorized household path, a foreign record ID is hidden.
    assert other.put(f"{rules_path(other)}/{preference['id']}", json=payload).status_code == 404
    assert other.delete(f"{rules_path(other)}/{preference['id']}").status_code == 404
    assert other.get(rules_path(other)).json() == []


def test_cook_can_read_but_cannot_change_meals_or_preferences(clients):
    home, cook = clients["household"], clients["cook"]
    assert cook.get(rules_path(cook)).status_code == 200
    rule = home.get(rules_path(home)).json()[0]
    data = {key: value for key, value in rule.items() if key not in {"id", "household_id"}}
    assert cook.put(path(cook), json={"guest_count": 9}).status_code == 403
    assert cook.post(rules_path(cook), json=data).status_code == 403
    assert cook.put(f"{rules_path(cook)}/{rule['id']}", json=data).status_code == 403
    assert cook.delete(f"{rules_path(cook)}/{rule['id']}").status_code == 403


def test_preference_crud_strictness_and_applicability(clients):
    home, cook = clients["household"], clients["cook"]
    rules = home.get(rules_path(home)).json()
    assert len(rules) == 4
    assert {rule["strictness"] for rule in rules} == {"required", "preferred", "target"}
    tuesday = get_meal(cook, "2026-12-08")
    assert any("Tuesday" in rule["description"] for rule in tuesday["applicable_rules"])
    assert not any("Tuesday" in rule["description"] for rule in get_meal(cook)["applicable_rules"])
    assert any(rule["weekly_count"] == 2 for rule in tuesday["applicable_rules"])
    assert not any(rule["category"] == "weekly_target" for rule in get_meal(cook, slot="breakfast")["applicable_rules"])
    data = {"description": "No peanuts", "category": "dietary", "strictness": "required", "schedule": "date", "applies_on": SATURDAY, "meal_slots": ["dinner"]}
    response = home.post(rules_path(home), json=data)
    assert response.status_code == 201
    rule_id = response.json()["id"]
    assert any(rule["id"] == rule_id for rule in get_meal(cook, SATURDAY)["applicable_rules"])
    assert not any(rule["id"] == rule_id for rule in get_meal(cook, SATURDAY, "lunch")["applicable_rules"])
    assert home.put(f"{rules_path(home)}/{rule_id}", json={**data, "description": "Avoid peanuts when possible", "strictness": "preferred"}).status_code == 200
    assert next(rule for rule in cook.get(rules_path(cook)).json() if rule["id"] == rule_id)["strictness"] == "preferred"
    assert home.delete(f"{rules_path(home)}/{rule_id}").status_code == 204
    assert not any(rule["id"] == rule_id for rule in cook.get(rules_path(cook)).json())


@pytest.mark.parametrize("invalid", [
    {"schedule": "weekdays", "weekdays": []}, {"schedule": "weekdays", "weekdays": [7]},
    {"schedule": "date"}, {"meal_slots": []}, {"description": " "},
    {"category": "weekly_target", "strictness": "target"}, {"strictness": "target"},
])
def test_invalid_food_rules_are_rejected(clients, invalid):
    home = clients["household"]
    data = {"description": "Vegetarian", "category": "dietary", "strictness": "required"}
    assert home.post(rules_path(home), json={**data, **invalid}).status_code == 422


def test_invalid_party_slot_and_date_range(clients):
    home = clients["household"]
    assert home.put(path(home), json={"is_party": True}).json()['serving_time'] == '19:00:00'
    assert home.put(path(home), json={"serving_time": "not-a-time"}).status_code == 422
    assert home.put(path(home, slot="snack"), json={}).status_code == 422
    assert home.get(f"/api/households/{home.household_id}/meals?start={SATURDAY}&end={FRIDAY}").status_code == 422
    assert home.get(f"/api/households/{home.household_id}/meals?start=9999-12-31&end=9999-12-31").status_code == 200


def test_absence_replacement_and_failed_save_are_atomic(clients, database):
    home = clients["household"]
    ids = [person["id"] for person in get_meal(home)["usual_diners"]]
    first = home.put(path(home), json={"guest_count": 2, "absent_diner_ids": ids[:2]}).json()
    assert first["portions"] == 4
    assert home.put(path(home), json={"guest_count": 1, "absent_diner_ids": ids[2:3]}).json()["portions"] == 4
    before = get_meal(home)

    def fail_absence_insert(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO meal_absences"):
            raise OperationalError("test failure", {}, Exception("private database error"))
    event.listen(database, "before_cursor_execute", fail_absence_insert)
    try:
        response = home.put(path(home), json={"guest_count": 99, "absent_diner_ids": ids[:1]})
        assert response.status_code == 503
        assert "private database error" not in response.text
    finally:
        event.remove(database, "before_cursor_execute", fail_absence_insert)
    assert get_meal(home) == before


def test_sign_in_required_logout_revokes_session_and_csrf_is_rejected(database):
    with TestClient(app) as client:
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/api/households/1/rules").status_code == 401
        assert client.post("/api/auth/login", json={"email": "household@kitchen.demo", "password": "wrong"}).status_code == 401
        response = client.post("/api/auth/login", json={"email": "household@kitchen.demo", "password": "KitchenDemo!2026"})
        assert response.status_code == 200
        assert "HttpOnly" in response.headers["set-cookie"]
        assert "SameSite=strict" in response.headers["set-cookie"]
        token = client.cookies.get(COOKIE)
        assert client.post("/api/auth/logout", json={}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert client.post("/api/auth/logout", json={}).status_code == 204
        client.cookies.set(COOKIE, token, path="/api")
        assert client.get("/api/auth/me").status_code == 401
