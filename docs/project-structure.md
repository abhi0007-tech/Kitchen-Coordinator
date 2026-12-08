# Project structure

The implementation includes password sessions and household/cook permissions,
food preferences and attendance, party plans, recipe selection and scaling,
sequential preparation estimates, shared pantry/grocery calculations, purchase
approvals and receipts, meal completion, LangGraph drafts, and private demo
sessions. The structure groups this existing behavior by responsibility.

There is one meal plan. The calendar, cook schedule, ingredient view, and
assistant all use the same meal records and backend calculations. There is no
separate schedule database or duplicate attendance calculation.

## Where to edit

| Change | Main implementation | Related validation or display |
| --- | --- | --- |
| Vegetarian rule | `backend/app/features/recipes/menu.py`: `dietary_checks()` and `menu_conflicts()` enforce mandatory diet | Recurrence: `meal_planning/service.py`: `applies()`. Input: `meal_planning/schemas.py`: `RuleInput`. UI: `frontend/src/features/meal-planning/FoodPreferences.jsx` and `frontend/src/components/DietaryChecks.jsx` |
| Cook's daily screen | `frontend/src/features/cook-schedule/TodayTomorrow.jsx` | Endpoint: `backend/app/features/meal_planning/routes.py`: `today_tomorrow()`. Shared meals: `meal_planning/service.py`: `calendar_view()`. Estimates: `recipes/menu.py`: `enrich_menu()` and `schedule_one_cook()` |
| LLM prompt | `backend/app/ai/prompts.py`: `COMMON`, `HOUSEHOLD`, `PLANNING`, `PANTRY` | Routing: `ai/graph.py`. Structured outputs: `ai/schemas.py`. Provider call: `integrations/llm.py`. Household resolution and manual-service reuse: `ai/proposals.py` |

Backend paths abbreviated in the third column are relative to
`backend/app/features/` for domain features and `backend/app/` for AI and
integrations.

## Boundaries

- `core/` holds settings, the injectable clock, authentication, permissions,
  strict shared input types, and decimal formatting.
- `db/session.py` owns the one engine, ORM base, and request-scoped database
  sessions. `db/models.py` registers each feature's models for migrations and
  command-line tools; it contains no duplicate table definitions.
- Feature `routes.py` files expose the existing API. `service.py` files contain
  shared domain operations used by the manual forms and assistant. Recipe and
  grocery calculations remain independent of HTTP handlers.
- `groceries/purchasing_*` keeps the existing party approval, spending,
  external-purchase, delivery, and meal-completion flow together. Party and meal
  models remain in `meal_planning/models.py`.
- `households/models.py` contains the existing accounts, memberships, diner
  roster, and assigned-cook role. There is no new household-settings or cook
  invitation screen. Sign-in has its own implemented frontend `auth/` feature.
  `frontend/src/features/households/HouseholdSwitcher.jsx` selects the active
  assignment; `frontend/src/lib/membershipWatcher.js` refreshes current access.
  See the [permission table](authorization.md) for role and revocation behavior.
- `ai/` owns draft state, structured outputs, allowlisted context, prompts,
  LangGraph routing, and PostgreSQL-backed usage reservations. See the
  [menu-suggestion guide](menu-suggestions.md) for limits and confirmation.
  `integrations/llm.py` handles provider HTTP calls and server-side credentials.
  Model proposals still pass through permission checks and domain services.
- `demo/` remains separate on both sides. Seed data, role switching, and the
  offline demo model are not copied into production feature implementations.

## Source tree

The tree below lists application sources, migrations, tests, and the principal
entry/configuration files. Python package `__init__.py` files, dependencies,
generated output, private environment files, and local tooling are omitted.

```text
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   ├── 063edbc9c4b0_assistant_drafts_and_meal_only_.py
│   │   │   ├── 39770eba4d4a_party_reviews_purchases_receipts_and_.py
│   │   │   ├── 46c0f55abcde_isolated_browser_demo_sessions.py
│   │   │   ├── 50669bd15888_households_preferences_and_meal_calendar.py
│   │   │   ├── 897ac321d5ef_order_quantity_conservation.py
│   │   │   ├── b83a32f906d1_shared_ai_usage_limits.py
│   │   │   ├── ea761e2fd0b5_shared_pantry_balances_and_external_.py
│   │   │   └── ec39c21633c8_recipes_ordered_menus_and_household_.py
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── app/
│   │   ├── ai/
│   │   │   ├── dependencies.py
│   │   │   ├── context.py
│   │   │   ├── drafts.py
│   │   │   ├── graph.py
│   │   │   ├── models.py
│   │   │   ├── prompts.py
│   │   │   ├── proposals.py
│   │   │   ├── routes.py
│   │   │   ├── schemas.py
│   │   │   └── usage.py
│   │   ├── core/
│   │   │   ├── auth.py
│   │   │   ├── auth_schemas.py
│   │   │   ├── clock.py
│   │   │   ├── config.py
│   │   │   ├── permissions.py
│   │   │   ├── quantities.py
│   │   │   ├── revisions.py
│   │   │   └── schemas.py
│   │   ├── db/
│   │   │   ├── models.py
│   │   │   └── session.py
│   │   ├── demo/
│   │   │   ├── integration.py
│   │   │   ├── legacy_seed.py
│   │   │   ├── model.py
│   │   │   ├── models.py
│   │   │   ├── routes.py
│   │   │   ├── seed.py
│   │   │   ├── sessions.py
│   │   │   └── smoke.py
│   │   ├── features/
│   │   │   ├── groceries/
│   │   │   │   ├── calculation.py
│   │   │   │   ├── models.py
│   │   │   │   ├── purchasing_routes.py
│   │   │   │   ├── purchasing_schemas.py
│   │   │   │   ├── purchasing_service.py
│   │   │   │   ├── routes.py
│   │   │   │   ├── schemas.py
│   │   │   │   └── service.py
│   │   │   ├── households/
│   │   │   │   └── models.py
│   │   │   ├── meal_planning/
│   │   │   │   ├── models.py
│   │   │   │   ├── routes.py
│   │   │   │   ├── schemas.py
│   │   │   │   └── service.py
│   │   │   ├── pantry/
│   │   │   │   ├── coverage.py
│   │   │   │   ├── models.py
│   │   │   │   ├── routes.py
│   │   │   │   ├── schemas.py
│   │   │   │   ├── service.py
│   │   │   │   └── units.py
│   │   │   └── recipes/
│   │   │       ├── catalog.py
│   │   │       ├── ingredients.py
│   │   │       ├── menu.py
│   │   │       ├── models.py
│   │   │       ├── routes.py
│   │   │       ├── schemas.py
│   │   │       └── service.py
│   │   ├── integrations/
│   │   │   └── llm.py
│   │   ├── assistant_smoke.py
│   │   ├── main.py
│   │   ├── reviewer_smoke.py
│   │   ├── seed.py
│   │   └── serve.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_assistant.py
│   │   ├── test_ai_limits.py
│   │   ├── test_authorization.py
│   │   ├── test_calculations.py
│   │   ├── test_config.py
│   │   ├── test_demo.py
│   │   ├── test_groceries.py
│   │   ├── test_llm.py
│   │   ├── test_menus.py
│   │   ├── test_planning.py
│   │   ├── test_planning_revisions.py
│   │   ├── test_purchasing.py
│   │   └── test_suggestions.py
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── requirements-dev.txt
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── app/
    │   │   ├── App.jsx
    │   │   ├── main.jsx
    │   │   └── styles.css
    │   ├── components/
    │   │   ├── ConnectionStatus.jsx
    │   │   └── DietaryChecks.jsx
    │   ├── demo/
    │   │   ├── DemoAssistantExamples.jsx
    │   │   ├── DemoBanner.jsx
    │   │   ├── DemoEntry.jsx
    │   │   ├── demo.css
    │   │   └── navigation.js
    │   ├── features/
    │   │   ├── assistant/
    │   │   │   └── AssistantPanel.jsx
    │   │   ├── auth/
    │   │   │   └── SignIn.jsx
    │   │   ├── cook-schedule/
    │   │   │   ├── MealCompletion.jsx
    │   │   │   └── TodayTomorrow.jsx
    │   │   ├── groceries/
    │   │   │   ├── Groceries.jsx
    │   │   │   └── Purchases.jsx
    │   │   ├── households/
    │   │   │   └── HouseholdSwitcher.jsx
    │   │   ├── meal-planning/
    │   │   │   ├── FoodPreferences.jsx
    │   │   │   ├── MealCalendar.jsx
    │   │   │   ├── PartyReview.jsx
    │   │   │   └── RuleList.jsx
    │   │   ├── pantry/
    │   │   │   └── PantryCheck.jsx
    │   │   └── recipes/
    │   │       ├── MealMenu.jsx
    │   │       └── SavedMenu.jsx
    │   └── lib/
    │       ├── api.js
    │       ├── api.test.js
    │       ├── apiBase.js
    │       ├── apiBase.test.js
    │       ├── dates.js
    │       ├── format.js
    │       ├── households.js
    │       ├── households.test.js
    │       ├── id.js
    │       ├── membershipWatcher.js
    │       └── membershipWatcher.test.js
    ├── index.html
    ├── package.json
    └── vite.config.js
```

## Running and deployment

Existing API URLs and environment variable names are retained. Alembic keeps its
standard `backend/alembic/` layout and published migration history. Apply the new
`b83a32f906d1` assistant usage counters (and preceding quantity checks) with
`alembic upgrade head`. See the
[calculation guide](meal-calculations.md) for shared functions, conditional edit
revisions, allocation behavior and purchase-history guarantees.

From `backend/`, use the existing commands:

```powershell
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

From `frontend/`, use `npm.cmd run dev`, `npm.cmd test`, and
`npm.cmd run build`. Vite's entry is now `src/app/main.jsx`; its `/api` proxy
and `dist/` output are unchanged.

Docker, Render, and Rancher still start `python -m app.serve`. The Dockerfile
copies the entire `backend/app/` package, so the new feature modules are
included without changing the build context. The existing `app.seed`,
`app.reviewer_smoke`, and optional live `app.assistant_smoke` commands remain
available. Configuration-only validation is now `python -m app.core.config`.
