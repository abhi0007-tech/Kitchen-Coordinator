# Today’s meals

After signing in and selecting a household, **Today** opens on the household’s
local date returned by FastAPI. Breakfast, lunch, and dinner always stay in
order. Dish names lead each card, followed by serving time, confirmed people,
mandatory dietary requirements, and party status. Guests are already included
in the displayed total; the household/guest breakdown is shown when applicable.

Use **Previous day**, **Next day**, and **Today** to navigate. **Weekly plan**
and **View full week** open the seven-day menu. On phones, select a day to read
three stacked meals; desktop shows the whole week. Opening a meal and returning
preserves the selected date. Demo role switching keeps the selected plan while
loading it again using the new server-verified identity.

## What each role does next

| State | Household | Cook |
| --- | --- | --- |
| Menu planned | **View meal**; **Edit dinner details** for attendance or time | **View cooking plan** for scaled ingredients, estimated starts, and ingredient coverage |
| Menu pending | “Your cook hasn’t chosen the dishes yet”; edit known attendance/time | **Choose dishes** opens the existing menu form for that exact meal |
| Everyone eating out | “Eating out · No cooking needed”; edit the meal to reopen attendance | Read the meal; no cooking plan or ingredient demand |
| Meal skipped | “No meal needed”; edit the meal to reopen it | Read-only meal; no cooking needed |
| Mandatory rule conflict | Read the rule and saved menu’s review flag | Review the conflict; a rejected selection shows the backend message beside that selected dish |

The household form includes **Mark household as eating out**, which marks its
usual diners absent for that meal. Guests remain separate and explicit. If
guests are still attending, the meal continues to need cooking for those guests.
**Skip this meal** remains the existing way to cancel the whole meal.

Meal details reuse the saved menu and backend cooking estimates. Ingredient
coverage uses the existing meal-specific pantry/grocery endpoint. Uncovered
items are named with their quantities and labelled provisional when stock or
delivery coverage is uncertain. The existing grocery screen handles pantry
checks, purchases, and incoming quantities; the dashboard does no allocation.

Loading, absent meal-slot responses, and failed requests have separate states.
A failure displays a retry action; it never means “No meal needed.” Ingredients
can fail independently while the saved menu remains readable.

## Existing APIs and limits

- `/api/households/{id}/schedule` supplies the local date, timezone, meal
  slots, menus, portions, times, rules, absences, guests, and cooking tasks.
- `/api/households/{id}/meals/{date}/{slot}` supplies the same exact meal.
- The existing `/ingredients` endpoint calculates scaled need and pantry/order
  coverage, including stock allocated to earlier meals.
- Manual meal/menu writes retain their existing server-side permissions,
  dietary validation, transaction handling, and revision checks.

New isolated demo sessions seed real, editable menus for the household's actual
local today. Those sample meals avoid rice so the separate Friday/Saturday
walkthrough retains its original rice calculation. Existing demo sessions are
not reseeded.

No model, migration, route, or permission was added for this daily UI. The API
has no custom party title or skip-reason field. The UI therefore labels parties
generically and does not assume a skipped meal means eating out. “Eating out”
requires every usual diner to be explicitly absent and no guests remaining.
Missing serving times stay unknown; estimated starts are shown only when the
backend supplies them.

## Checks

From `frontend/`, run `npm.cmd test` and `npm.cmd run build`. With the test
database configured, from `backend/` run:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/browser/test_daily_plan.py tests/browser/test_weekly_plan.py tests/browser/test_guided_demo.py -q --tb=short
```

Synthetic PostgreSQL data drives the real React/FastAPI flows for a normal day,
one pending menu, lunch marked as eating out through the household form, and a
vegetarian dinner party for 12. Checks cover both roles at desktop and phone
widths, dish information in the first phone viewport, visible keyboard focus,
back navigation, named ingredient shortages, dietary rejection without menu
loss, and retries after failed meal, week, and ingredient requests. Browser
emulation is used; no physical phone or paid provider is required.
