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

The [simplified workspace](simple-kitchen-ui.md) keeps four everyday sections in
the sidebar, adds meal-slot buttons and dish search, and delivers household dish
requests to the cook's in-app inbox. The full calendar stays under **More kitchen
tools**. Pantry balances can also be checked directly from **Pantry**.

| State | Household | Cook |
| --- | --- | --- |
| Menu planned | **View meal**; **Edit dinner details** for attendance or dietary rules | **View cooking plan** for scaled ingredients, estimated starts, and ingredient coverage |
| Menu pending | “Your cook hasn’t chosen the dishes yet”; request dishes or edit attendance | **Choose dishes** opens the existing menu form for that exact meal |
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

## Dish requests and default times

Open a meal as the household and use **What would you like for breakfast?**
(or lunch/dinner). Choose up to three catalog dishes and **Send dish request to
cook**. This saves a request, not a confirmed menu. The cook sees **Requested by
the household**, selects **Use requested dishes**, reviews, and **Save menu**.
The existing cook-only menu permission is unchanged. Requests can be cleared
without clearing the menu. Mandatory diet checks and meal revisions apply.

`PUT /api/households/{id}/meals/{date}/{slot}/dish-request` accepts catalog
`recipe_ids` and the meal's `expected_version`. Requests persist on that meal
through the `d61c8b240a79` migration; both roles read `requested_dishes` in the
existing calendar response. AI planning receives these dish preferences.

FastAPI supplies local defaults: **8 AM breakfast, 1 PM lunch, 7 PM dinner**.
Existing explicit times are kept. The forms no longer ask users to set a time;
the API still accepts explicit times for existing integrations and message
requests. Omitting a time preserves it or uses the slot default. Cooking and
grocery deadlines use these same effective times.

The API has no custom party title or skip reason. “Eating out” requires every
usual diner to be absent and no guests remaining.

## Where AI is used

**Kitchen assistant** interprets messages and pantry observations and proposes
catalog menus. **Weekly plan → Suggest my week** proposes seasonal regional
menus. The provider is called server-side in `app/integrations/llm.py`; the
browser never calls Groq or receives its credential. `app/ai/graph.py` routes
the focused steps; `app/ai/weekly.py` owns the weekly suggestion graph.

**Review request** means inspect before saving. Existing/proposed values,
dates, diners, and ingredients are shown; nothing is applied until **Confirm
displayed changes**. The user can edit or discard a draft. FastAPI performs
permissions, hard dietary validation, scaling, schedules, and grocery allocation;
these calculations do not come from the LLM. Offline demo responses are labelled
and are not a live provider test. Manual dish requests do not call the LLM.

## Checks

From `frontend/`, run `npm.cmd test` and `npm.cmd run build`. With the test
database configured, from `backend/` run:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/browser/test_daily_plan.py tests/browser/test_weekly_plan_journey.py tests/browser/test_guided_demo.py tests/browser/test_dish_request_journey.py -q --tb=short
```

Synthetic PostgreSQL data drives the real React/FastAPI flows for a normal day,
one pending menu, lunch marked as eating out through the household form, and a
vegetarian dinner party for 12. Checks cover both roles at desktop and phone
widths, dish information in the first phone viewport, visible keyboard focus,
back navigation, named ingredient shortages, dietary rejection without menu
loss, and retries after failed meal, week, and ingredient requests. Browser
emulation is used; no physical phone or paid provider is required.
