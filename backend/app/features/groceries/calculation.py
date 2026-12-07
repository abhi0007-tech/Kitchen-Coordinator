"""Pure allocation of confirmed stock and eligible incoming orders by deadline."""

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, localcontext

from app.core.quantities import decimal_text
from app.features.pantry.units import canonical


ZERO = Decimal(0)


def calculate_groceries(meals, pantry, orders, coverages=None):
    with localcontext() as context:
        context.prec = 50
        return _calculate(meals, pantry, orders, coverages or [])


def _calculate(meals, pantry, orders, coverages):
    needs = []
    for meal in meals:
        if meal["skipped"] or meal.get('completed_at') or meal["portions"] == 0:
            continue
        tasks = {task["recipe_id"]: task for task in meal["cooking_tasks"]}
        for position, recipe in enumerate(meal["menu"]):
            combined = defaultdict(Decimal)
            for ingredient in recipe["ingredients"]:
                key, unit, quantity = canonical(ingredient["name"], ingredient["unit"], ingredient["quantity"])
                combined[(key, unit)] += quantity
            for (key, unit), quantity in combined.items():
                needs.append({"ingredient_key": key, "unit": unit, "quantity": quantity,
                              "meal_id": meal.get('id'),
                              "meal_date": meal["meal_date"], "slot": meal["slot"], "recipe_id": recipe["id"],
                              "recipe_name": recipe["name"], "position": position,
                              "deadline": tasks.get(recipe["id"], {}).get("estimated_start"),
                              "grocery_choices": [rule for rule in meal["applicable_rules"] if rule["category"] == "grocery"]})
    needs.sort(key=lambda item: (
        item["deadline"].astimezone(timezone.utc) if item["deadline"] else datetime.max.replace(tzinfo=timezone.utc),
        item["meal_date"], ("breakfast", "lunch", "dinner").index(item["slot"]), item["position"], item["ingredient_key"], item["unit"],
    ))
    stock = {(row["ingredient_key"], row["unit"]): row for row in pantry}
    stock_left = {key: row["quantity"] if row["state"] == "confirmed" else ZERO for key, row in stock.items()}
    order_left = {row["id"]: row["outstanding_quantity"] if row["status"] == "outstanding" else ZERO for row in orders}
    ordered = sorted(orders, key=lambda row: (row["expected_arrival"] or datetime.max.replace(tzinfo=timezone.utc), row["id"]))
    units = defaultdict(set)
    for row in needs + pantry + [row for row in orders if row["status"] == "outstanding"]:
        units[row["ingredient_key"]].add(row["unit"])
    groups = {}
    coverage_left = {(row['meal_id'], row['ingredient_key'], row['unit']): Decimal(row['quantity'])
                     for row in coverages if row['valid']}
    for need in needs:
        key = (need["ingredient_key"], need["unit"])
        balance = stock.get(key)
        unknown = balance is None or balance["state"] != "confirmed"
        group = groups.setdefault(key, {
            "ingredient_key": key[0], "ingredient": key[0].capitalize(), "unit": key[1],
            "total_needed": ZERO, "stock_covered": ZERO, "orders_covered": ZERO, "remaining_to_buy": ZERO, "meal_coverage": ZERO,
            "needs_check": unknown, "missing_time": False,
            "unit_review": len(units[key[0]]) > 1 or key[1] not in {"g", "ml", "count"},
            "pantry": balance, "allocations": [], "grocery_choices": [],
        })
        from_stock = min(stock_left.get(key, ZERO), need["quantity"])
        stock_left[key] = stock_left.get(key, ZERO) - from_stock
        remainder = need["quantity"] - from_stock
        coverage_key = (need['meal_id'], *key)
        from_coverage = min(coverage_left.get(coverage_key, ZERO), remainder) if unknown else ZERO
        coverage_left[coverage_key] = coverage_left.get(coverage_key, ZERO) - from_coverage
        remainder -= from_coverage
        incoming = []
        if need["deadline"] is not None:
            for order in ordered:
                if (order["status"] != "outstanding" or order["ingredient_key"] != key[0] or order["unit"] != key[1]
                        or order["expected_arrival"] is None or order["expected_arrival"] > need["deadline"]):
                    continue
                credited = min(order_left[order["id"]], remainder)
                if credited:
                    incoming.append({"order_id": order["id"], "quantity": decimal_text(credited)})
                    order_left[order["id"]] -= credited
                    remainder -= credited
                if remainder == 0:
                    break
        from_orders = sum((Decimal(row["quantity"]) for row in incoming), ZERO)
        group["total_needed"] += need["quantity"]
        group["stock_covered"] += from_stock
        group["orders_covered"] += from_orders
        group["remaining_to_buy"] += remainder
        group['meal_coverage'] += from_coverage
        group["missing_time"] |= need["deadline"] is None
        allocation = {key: value for key, value in need.items() if key not in {"quantity", "grocery_choices", "ingredient_key", "unit", "position"}}
        allocation.update({"needed": decimal_text(need["quantity"]), "stock_covered": decimal_text(from_stock),
                           "orders_covered": decimal_text(from_orders), "remaining_to_buy": decimal_text(remainder),
                           "meal_coverage": decimal_text(from_coverage),
                           "incoming": incoming, "delivery_coverage_confirmed": need["deadline"] is not None,
                           "grocery_choice_ids": [rule["id"] for rule in need["grocery_choices"]]})
        group["allocations"].append(allocation)
        existing = {rule["id"] for rule in group["grocery_choices"]}
        group["grocery_choices"].extend(rule for rule in need["grocery_choices"] if rule["id"] not in existing)
    items = []
    for key, group in sorted(groups.items()):
        for field in ("total_needed", "stock_covered", "orders_covered", "remaining_to_buy", "meal_coverage"):
            group[field] = decimal_text(group[field])
        group["provisional"] = group["needs_check"] or group["missing_time"] or group["unit_review"]
        group["planning_stock_remaining"] = decimal_text(stock_left.get(key, ZERO))
        group['coverage_checks'] = [row for row in coverages if (row['ingredient_key'], row['unit']) == key]
        group['needs_recheck'] = any(row['status'] == 'needs_recheck' for row in group['coverage_checks'])
        if group["pantry"]:
            group["pantry"] = {**group["pantry"], "quantity": None if group["pantry"]["quantity"] is None else decimal_text(group["pantry"]["quantity"])}
        items.append(group)
    incoming = []
    for order in orders:
        matching = [need for need in needs if need["ingredient_key"] == order["ingredient_key"] and need["unit"] == order["unit"]]
        deadlines = [need["deadline"] for need in matching if need["deadline"] is not None]
        late_for = [{"meal_date": need["meal_date"], "slot": need["slot"], "recipe_name": need["recipe_name"], "deadline": need["deadline"]}
                    for need in matching if need["deadline"] is not None and order["expected_arrival"] is not None and order["expected_arrival"] > need["deadline"]]
        if order["status"] == "cancelled":
            timing = "cancelled"
        elif order["expected_arrival"] is None:
            timing = "eta_unknown"
        elif not matching:
            timing = "unit_review" if order["ingredient_key"] in units and len(units[order["ingredient_key"]]) > 1 else "not_needed"
        elif not deadlines:
            timing = "deadline_missing"
        elif any(need["deadline"] is None for need in matching) and all(order["expected_arrival"] > deadline for deadline in deadlines):
            timing = "deadline_missing"
        elif all(order["expected_arrival"] > deadline for deadline in deadlines):
            timing = "late"
        else:
            timing = "on_time"
        allocated = order["outstanding_quantity"] - order_left[order["id"]] if order["status"] == "outstanding" else ZERO
        incoming.append({**order, "outstanding_quantity": decimal_text(order["outstanding_quantity"]),
                         "allocated_quantity": decimal_text(allocated),
                         "unallocated_quantity": decimal_text(order_left[order["id"]]),
                         "timing_status": timing, "late_for": late_for,
                         "missing_deadline_for": [{"meal_date": need["meal_date"], "slot": need["slot"], "recipe_name": need["recipe_name"]}
                                                  for need in matching if need["deadline"] is None]})
    return {"items": items, "orders": incoming}


def for_meal(plan, meal_date, slot):
    """Project the shared allocations, without recalculating/resetting supply."""
    with localcontext() as context:
        context.prec = 50
        return _for_meal(plan, meal_date, slot)


def _for_meal(plan, meal_date, slot):
    result = []
    for item in plan["items"]:
        allocations = [row for row in item["allocations"] if row["meal_date"] == meal_date and row["slot"] == slot]
        if not allocations:
            continue
        projected = {**item, "allocations": allocations,
                     "planning_totals": {key: item[key] for key in ("total_needed", "stock_covered", "orders_covered", "remaining_to_buy", "meal_coverage")}}
        for target, source in [("total_needed", "needed"), ("stock_covered", "stock_covered"),
                               ("orders_covered", "orders_covered"), ("remaining_to_buy", "remaining_to_buy"), ('meal_coverage', 'meal_coverage')]:
            projected[target] = decimal_text(sum((Decimal(row[source]) for row in allocations), ZERO))
        projected["missing_time"] = any(row["deadline"] is None for row in allocations)
        projected["provisional"] = projected["needs_check"] or projected["missing_time"] or projected["unit_review"]
        projected['coverage_checks'] = [row for row in projected['coverage_checks'] if row['meal_date'] == meal_date and row['slot'] == slot]
        projected['needs_recheck'] = any(row['status'] == 'needs_recheck' for row in projected['coverage_checks'])
        applicable_ids = {rule_id for row in allocations for rule_id in row["grocery_choice_ids"]}
        projected["grocery_choices"] = [rule for rule in item["grocery_choices"] if rule["id"] in applicable_ids]
        result.append(projected)
    return result
