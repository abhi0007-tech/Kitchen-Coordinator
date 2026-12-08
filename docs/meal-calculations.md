# Meal calculations and inventory planning

The calendar, cook schedule, ingredient checks, grocery list and LangGraph
previews read the same backend calculations. React displays returned quantities;
the model proposes changes and never supplies authoritative stock arithmetic.

## Shared functions

| Responsibility | Implementation under `backend/app/` |
| --- | --- |
| Usual diners minus unique absences, plus additional guests; skipped meals are zero | `features/meal_planning/service.py`: `calculate_portions()` |
| Current meal, saved menu and one-cook schedule | `features/meal_planning/service.py`: `calendar_view()`; `features/recipes/menu.py`: `enrich_menu()`, `schedule_one_cook()` |
| Scale each dish to the whole headcount | `features/recipes/ingredients.py`: `scale_ingredients()` |
| Combine ingredients by canonical name and compatible unit, retaining dishes | `features/recipes/ingredients.py`: `dish_requirements()`, `meal_requirements()` |
| Required dietary checks and conflicts | `features/recipes/menu.py`: `menu_conflicts()`, `rule_conflicts()` |
| Compatible units | `features/pantry/units.py`: `canonical()` |
| Allocate physical stock, meal-only coverage and on-time incoming quantities | `features/groceries/calculation.py`: `calculate_groceries()` |
| Read one household plan and project its allocations into a screen | `features/groceries/service.py`: `grocery_plan()`; `features/groceries/calculation.py`: `project_items()`, `for_meal()` |
| Review revisions and conditional manual writes | `core/revisions.py`; permission-checked feature services |
| Party cost totals, receipts and completion | `features/groceries/purchasing_service.py` |

AI previews execute the same manual services in a savepoint, calculate the
result, then roll back. Confirmation rechecks permissions and the saved-kitchen
fingerprint before applying the entire draft transaction.

## Rules and quantities

- Every selected dish serves the current whole-meal headcount. Base recipes
  remain unchanged. A party updates its existing date/slot instead of adding a
  second family meal. Absences remain specific to that meal; cooks are not diners.
- Required recurring and date-specific dietary rules, plus meal-specific rules,
  apply together before a menu can be saved. There is no implicit party override
  for a vegetarian date. Later rule changes flag saved dishes without erasing them.
- Opposing mandatory vegetarian/vegan and non-vegetarian instructions stop menu
  saves and name the rules for household resolution. Unrecognized mandatory
  dietary text still requires an explicit supported dietary check. Recognizing
  a conflict does not invent a rule that every side dish must contain meat.
- Weekly targets remain advisory. Required/preferred grocery choices such as
  organic vegetables remain attached to the relevant ingredient allocations;
  they do not change dietary validation or measured quantities.
- Scaling and aggregation use decimal arithmetic with 50 significant digits.
  Compatible mass, volume and count aliases are normalized explicitly: for
  example, `0.25 kg` is `250 g`. Cups, weights and volumes remain separate when
  density or a conversion factor is missing, with unit-review warnings.

## Shared stock across date windows

Confirmed pantry quantities are absolute measurements, not additions. Unknown
stock remains distinct from confirmed zero. A repeated 250 g check still means
250 g. Only delivery confirmation adds received stock; only meal completion
deducts reviewed usage.

Allocation processes dish requirements by estimated cooking start time. Each
unit of stock or eligible outstanding delivery is credited once, with the
remainder carried forward. ETA must be on or before that dish's deadline.
Cancelled, late and unknown-ETA supply does not cover the affected deadline.
Missing cooking times leave delivery coverage unconfirmed. Meal-only coverage
offers no assumed leftovers and becomes stale after requirement changes.

A narrower screen projects this shared allocation instead of resetting supply.
Earlier unfinished saved meals keep their allocation even outside the visible
window; `allocation_start` reports that horizon. Overdue plans therefore need
to be completed, skipped or cleared rather than silently releasing their stock.
Skipped and completed meals contribute no future demand. Reads and recalculation
never change physical balances, incoming quantities or purchase history.

## Concurrent edits and retries

All domain writers serialize on the household row in one PostgreSQL transaction.
Read-only calendar and grocery requests hold a shared household lock while
assembling their response. No such read lock is held across an LLM call.
Writers refresh cached ORM state after acquiring their lock.

The React meal, menu, party-plan, pantry and order-correction forms send
`expected_version` from their saved view. A different intervening edit returns
HTTP 409 with the current record and a reload instruction. A retry of an already
applied replacement does not add guests, stock or dishes again. Legacy API
clients may omit this optional field to retain their existing unconditional
PUT behavior; integrations should echo the revision to protect stale forms.

Purchase proposals and receipts use household-scoped action keys. A purchase is
recorded once; a receipt moves quantity from outstanding to physical stock once;
completion records actual usage once. Party/headcount/menu changes require a
fresh approval version where applicable. They never delete recorded purchases,
change their costs or automatically cancel surplus incoming supply.

Migration `897ac321d5ef` adds PostgreSQL checks that ordered quantity equals
outstanding plus received plus cancelled quantities, and cancelled lines have
no outstanding quantity. Existing unique keys and household foreign keys remain
in force. The migration validates historical rows without rewriting them; any
inconsistent legacy history must be reviewed before upgrading.

## Fixed-date regression examples

The isolated acceptance test uses **Saturday, 5 December 2026**, a separate
vegetarian recipe serving four with **200 g rice**, twelve diners, **250 g usable
rice**, and no other demand or orders. It does not alter the demo's jeera-rice
recipe, which uses 300 g per four servings.

| Check | Before consolidation | Current result |
| --- | --- | --- |
| Isolated required rice: `200 × 12 ÷ 4` | 600 g | 600 g |
| Isolated shortage: `600 − 250` | 350 g | 350 g |
| Reopen or retry confirmation | Read-only/idempotent paths existed | Repeated reads, menu replacement and stubbed AI confirmation remain 350 g |
| Open Saturday alone: Friday needs 150 g; Saturday 900 g; stock 500 g | Earlier allocation omitted; 400 g shortage | Friday keeps 150 g; Saturday receives 350 g and needs 550 g |

Tests also cover compatible/incompatible units, mandatory-rule rejection without
menu loss, concurrent household/cook edits, stale pantry and ETA edits, and
headcount reduction after shopping with receipt/completion retries. Tests use
disposable PostgreSQL schemas with migration upgrade/downgrade/upgrade and
stubbed models; they need no paid provider key.

```powershell
# From backend/
..\.venv\Scripts\python.exe -m pytest -q --tb=short
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m alembic check

# From frontend/
npm.cmd test
npm.cmd run build
```

Product decisions still requiring household input are which contradictory hard
instruction to change, and any ingredient-specific conversion not present in
the unit table. The app surfaces these rather than selecting a precedence or
assuming a density. Automatic external cancellation or return of surplus
purchases is not implemented; purchase history remains intact.
