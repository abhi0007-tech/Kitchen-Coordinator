# Weekly Indian meal plan

**Today** is the first screen after choosing a household; **Weekly plan** is
one click away. It shows seven days of breakfast, lunch, and dinner, including
dish names, confirmed diners, serving times, and mandatory dietary rules. On
phones, a day selector shows three stacked meals and makes Saturday easy to
reach. Returning from a meal preserves that selection. **View meal** opens that
exact meal’s details.

## Suggest, review, and save

1. Sign in as the assigned cook and open **Weekly plan**.
2. Choose a week. **Suggestion preferences** defaults to **North India**,
   **Vegetarian**, and **90 minutes per meal**. Region, menu style, and time
   can be changed before requesting a draft.
3. Select **Suggest my week**. The configured server-side LLM proposes menus
   for empty, active meals. Existing saved menus, skipped meals, and completed
   meals are preserved.
4. Review the **Draft** labels and reasons. **Edit suggestion** replaces a dish;
   **Update review** checks the edited selection again on the server.
5. **Confirm weekly menu** saves the proposed menus together. **Discard draft**
   leaves the shared meal calendar unchanged. A saved menu can later be changed
   through **View meal → Change dishes** as the cook.

Household users see confirmed menus and edit attendance, guests, rules, and
dish requests through the existing meal form. Serving defaults are 8 AM, 1 PM, and 7 PM; existing explicit times are kept. Menu confirmation remains a cook action.
Increasing or reducing attendance automatically updates ingredient scaling and
groceries without re-saving recipes. Both roles read the same meal records.

## Seasonal guide and recipe collection

The collection contains 15 catalog dishes, including poha, upma, besan chilla,
idli with sambar, palak paneer, chana masala, khichdi, lauki dal, bhindi, roti,
dal tadka, jeera rice, aloo gobi, chicken curry, and egg bhurji.

Suggestions use a curated, approximate Indian month/season guide for the chosen
region and week. It is not a weather forecast or a live local produce feed.
North India is the default; South India and Western India are selectable. The
model receives seasonal hints, eligible catalog dishes, food rules and advisory
preferences, confirmed diners, party status, serving times, preparation limits,
and relevant pantry observations. Local availability can be handled by editing
the dishes. No nutritional adequacy or market price is inferred.

Base quantities, units, and preparation/cooking times belong to the recipes.
Each selected dish serves the whole meal's current headcount. FastAPI performs
diet checks, scaling, sequential cooking estimates, and shared grocery allocation.
Default serving times also drive cooking estimates and delivery deadlines. Party approval and
purchase limits use the existing review flow; this feature does not estimate
missing prices, approve spending, order groceries, or change physical stock.

## Try it in the demo

**Try demo → Cook → Weekly plan → Suggest sample week → review → Confirm weekly menu.**

Select **Weekly plan** to open the demo’s explicit scenario week with labelled
**Example** dishes for empty meals.
Today's seeded menus and Friday dinner are already saved. The other examples
are read-only suggestions, not saved meals, and do not create
grocery demand. **Suggest sample week** uses the explicit offline demo model
through LangGraph. It is not a live provider call or a fallback after failure.
Refresh preserves saved menus, the demo household, and the selected role.

Use **Show walkthrough** for the separate Saturday party example. If presenting
the fixed 250 g → 100 g rice calculation, use a fresh independent demo session
and follow that four-step guide before confirming other weekly menus. Additional
confirmed meals contribute real demand to the shared grocery list.

## Implementation and verification

- Screen: `frontend/src/features/meal-planning/WeeklyMealPlan.jsx` and `weekly.css`.
- Recipes and planning hints: `backend/app/features/recipes/indian_catalog.py`.
- LangGraph prompt and structured output: `backend/app/ai/weekly.py`.
- Household week/draft endpoints: `backend/app/ai/weekly_routes.py`.
- Catalog data migration: `c94b71e25a06`. Inserts new slugs without replacing
  existing bases; downgrade preserves recipes that saved menus may reference.

The planner uses one bounded LangGraph node and the existing provider adapter,
timeouts, retries, output limits, and shared usage reservations. Drafts are scoped
to the signed-in user and household. Permissions are checked before generation
and confirmation. A kitchen change after preview refreshes the proposal and
requires another review. Confirmation retries cannot apply a menu twice.
Invalid recipes and failed providers leave saved kitchen data unchanged; manual
menu selection stays available.

From `frontend/`:

```powershell
npm.cmd test
npm.cmd run build
```

With a disposable PostgreSQL database configured, from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/test_weekly_plan.py tests/test_authorization.py tests/browser -q --tb=short
```

Tests use fake models or the labelled offline demo model. The browser journey
confirms a week, edits a suggestion, refreshes both roles, and checks Saturday's
12 → 10 diners, 600 → 500 g dal, and 900 → 750 g rice. Responsive checks use
Chromium browser emulation at 320, 390, 820, and 1280 px, not a physical phone.
