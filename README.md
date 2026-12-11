# Kitchen Coordinator

[Live app](https://kitchen-coordinator-demo.onrender.com) ·
[80-second walkthrough](docs/reviewer-walkthrough.md)

A full-stack meal planning app that connects a household and its cook through
one shared calendar, ingredient plan, and grocery list.

Built with **React, FastAPI, PostgreSQL, and LangGraph**.

[Try the scenario](#try-the-demo) · [Architecture](#architecture) ·
[Run locally](#run-locally) ·
[Deploy to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator)

## Features

- **Today at a glance:** breakfast, lunch, and dinner lead both dashboards, with
  prominent dish names, serving times, people, and dietary rules. Pending menus
  clearly identify the next action for the cook or household.
- **Weekly Indian menus:** see breakfast, lunch, and dinner for all seven days.
  The cook can request a seasonal, region-aware suggestion, edit its dishes,
  and confirm the week. North India and vegetarian meals are the defaults.
- **Simple navigation:** Today opens first and the weekly plan is one click
  away. An optional Start here guide explains the other kitchen tools.
- **Household meal calendar:** manage diners, absences, guests, skipped meals,
  party times, budgets, and dietary requirements.
- **Recipe planning:** validate mandatory dietary rules, scale each dish to the
  current headcount, and estimate a sequential cooking schedule.
- **Shared pantry and groceries:** convert compatible units and allocate stock
  and on-time deliveries across meals without double-counting supply.
- **Approvals and inventory:** review party plans and spending, record external
  purchases and partial deliveries, and deduct reviewed usage on meal completion.
- **Kitchen assistant:** turn requests into structured, editable previews with
  clarification, confirmation, stale-preview checks, and safe retries.
- **Isolated demo sessions:** explore both Household and Cook roles in a private
  four-person kitchen with saved edits preserved on refresh.

## Architecture

```mermaid
flowchart LR
    UI["React dashboards"] -->|"Session-authenticated /api"| API["FastAPI"]
    API --> DB[("PostgreSQL")]
    API --> GRAPH["LangGraph workflow"]
    GRAPH --> MODEL["Configured LLM or offline demo model"]
    GRAPH -->|"Structured proposals"| API
```

| Layer | Technology and responsibility |
| --- | --- |
| Frontend | React with JavaScript/JSX and Vite; household and cook dashboards |
| API | FastAPI and Pydantic; authentication, permissions, validation, and calculations |
| Persistence | PostgreSQL, SQLAlchemy, psycopg, and Alembic migrations |
| Assistant | LangGraph request/pantry workflow and a focused weekly-menu planner |
| Deployment | Docker with a single frontend/API origin; Render and Rancher configuration |

The model interprets requests and proposes recipes. FastAPI resolves household
records and calculates portions, ingredient quantities, cooking times, stock
coverage, spending limits, and approval state. Drafts stay private to the
signed-in identity and household; kitchen data changes only after confirmation.

Provider credentials remain on the server. Try demo uses labelled offline
responses for repeatable examples; the same workflow supports a configured
OpenAI-compatible provider. See [Configuration and secrets](docs/configuration.md).

Pantry observations replace measured balances. “Enough for tonight” records
meal-specific coverage without inventing stock for later meals. Purchases are
made externally and recorded in the app; receipt and meal-completion retries
apply stock changes once.

## Project structure

React startup and navigation live in `frontend/src/app/`. Implemented screens
are grouped in `features/`; shared controls and API/date helpers live in
`components/` and `lib/`. The isolated demo stays in its own `demo/` module.

FastAPI registers routers in `backend/app/main.py`. Backend features own their
models, schemas, routes, and services. Configuration and permissions live in
`core/`, the shared engine and model registry in `db/`, LangGraph and prompts in
`ai/`, and the server-side LLM client in `integrations/`. The cook's schedule is
a view of the same meal records used by the household calendar.

See the [complete source tree and editing guide](docs/project-structure.md) for
where to change dietary rules, the cook's daily screen, and LLM prompts.
The [household permission table](docs/authorization.md) documents role boundaries,
assignment revocation, nested record checks, and AI access.
The [calculation guide](docs/meal-calculations.md) covers shared ingredient
requirements, stock allocation across date windows, stale edits, and purchase
history, with the isolated 600 g required / 350 g shortage example.
The [menu-suggestion guide](docs/menu-suggestions.md) explains minimal provider
context, catalog validation, draft confirmation, shared usage limits and manual
fallback when the provider is unavailable.

## See today’s meals

The main workspace has **Today, Weekly plan, Pantry, and Groceries** in a desktop
sidebar and a compact phone menu. **More kitchen tools** holds the advanced
screens. Breakfast/lunch/dinner buttons open the exact meal and a searchable
dish picker. Household dish requests appear in the cook's notification bell;
the cook reviews them before saving a menu. See the [simple UI and notification
walkthrough](docs/simple-kitchen-ui.md).

Sign in and choose a household. **Today** shows all three meal slots. Use
**Previous day**, **Next day**, or **Today** to change dates. Household members
can **View meal** or **Edit dinner details**; the cook can **View cooking plan**
or **Choose dishes** when a menu is pending. Meal details include scaled
ingredients, preparation estimates, and ingredient shortages from FastAPI.

**Weekly plan** stays one click away. On phones, choose a day to read its three
stacked meals. Returning from a meal preserves the selected date. See the
[daily-plan guide](docs/daily-meal-plan.md) for states and API limitations.

Household members can open **View meal**, choose breakfast/lunch/dinner dishes,
and **Send dish request to cook**. The cook reviews **Requested by the household**,
selects **Use requested dishes**, then **Save menu**. Requests stay separate from
the confirmed menu. Meal times default to **8 AM / 1 PM / 7 PM**; previously
saved times are kept and time-entry controls are hidden.

**Review request** is a check before saving, not an automatic calendar change.
The LLM interprets messages and proposes menus; FastAPI calculates quantities
and checks rules. See the [daily-plan guide](docs/daily-meal-plan.md) for the
request flow, default-time behavior, and exact AI entry points.

## Try the weekly menu

As the cook: **Weekly plan → Suggest my week → review or edit dishes → Confirm
weekly menu**. Both roles then see the saved dishes, diners, and serving times.
In Try demo, the button is **Suggest sample week** and uses labelled offline
responses. Empty-meal examples do not affect groceries until confirmed.

Seasonal suggestions use an approximate regional guide and the existing food
rules; local availability can be handled by changing dishes. See the
[weekly meal-plan guide](docs/weekly-meal-plan.md) for the demo path, permissions,
recipe collection, and editing instructions.

## Try the demo

Select **Try demo** in the lower-right corner. No account is needed. Your private
session includes Anita, Rahul, Meera, and Arjun, with Priya as the assigned cook.
Today opens first with real, editable sample menus in new demo sessions. The
weekly menu is one click away, with clearly labelled
unsaved sample dishes for empty meals. Select
**Show walkthrough** for the four-step dinner guide, which opens the right screen
and switches demo roles for you.
The **Household / Cook** buttons also let you explore either side directly.

1. **Show walkthrough → Plan → Open household request → Use Saturday example → Review request.**
   Review eight additional guests, a vegetarian dinner at 7 PM, and a ₹3,000
   budget. Confirm the change from **4 to 12 diners**.
2. **Show walkthrough → Menu → Open cook’s menu.** Add **Dal tadka**, then **Jeera rice**, and
   save the menu. The backend calculates **600 g dal**, **900 g rice**, and
   **6 g cumin**. Estimated starts are **5:55 PM** and **6:35 PM**.
3. **Show walkthrough → Groceries → Open shared grocery list.** Friday already needs 150 g rice.
   With 500 g on hand and a 300 g delivery due Saturday at 5 PM, the shared
   list shows **250 g rice to buy**.
4. **Show walkthrough → Revise → Edit Saturday guests.** Change additional guests from eight to six
   and save. Both roles now show **10 diners**, the saved menu needs **750 g
   rice**, and the shared purchase quantity becomes **100 g**.
   Reopen the guide and select **View revised grocery list** to see the result.
5. Refresh and select **Show walkthrough** to check persistence. The tour remembers your selected step and shows
   saved diners, menu, rice demand, and shopping quantity from the backend. In the
   calendar's **Plan with a message** section, select **New request** if needed,
   then **Try a clarification**, preview, and answer “eight total.” Discard that
   draft if you want to keep the saved dinner unchanged.

The guide displays explicit Friday/Saturday scenario dates. Its summaries use
the same meal and grocery endpoints as the dashboards; following a tour step
does not automatically save or reset kitchen data. **More kitchen tools** opens
food preferences and purchases. Party costs and approval live under **Party
budget & owner approval** in the meal detail. Use separate
browser profiles or normal/private sessions to explore independent demo
households; tabs in one profile share the same session.

[80-second walkthrough script](docs/reviewer-walkthrough.md)

## Run locally

Prerequisites: Python 3.12, Node.js 22, and Docker Desktop with Linux containers.
The commands below use Windows PowerShell.

```powershell
git clone --branch refactor/project-structure https://github.com/abhi0007-tech/Kitchen-Coordinator.git
cd Kitchen-Coordinator
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
docker compose up -d --wait db
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

In a second terminal, from the repository root:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

| Service | Local URL |
| --- | --- |
| App | http://127.0.0.1:5173 |
| API health | http://127.0.0.1:8001/api/health |
| API readiness | http://127.0.0.1:8001/api/ready |
| API documentation | http://127.0.0.1:8001/docs |

Vite proxies `/api` to FastAPI on port 8001. PostgreSQL persists in a named
Docker volume. The root environment example supplies matching local database
settings; optional provider settings belong in ignored `backend/.env`.
See the [configuration guide](docs/configuration.md) for precedence, public
frontend variables, and production secrets.

For production-style single-origin startup after building `frontend/`, run
`..\.venv\Scripts\python.exe -m app.serve` from `backend/`. It applies migrations
under the database lock before serving the built app and API on port 8001. The deployment
[operations guide](docs/deployment-operations.md) covers the container workflow.

## Tests

Tests use synthetic households in a disposable PostgreSQL schema. The default
suite blocks external provider HTTP and uses fake models. Chromium tests drive
the built React app and real FastAPI server with separate owner/cook sessions,
including the guided demo, party approval, purchases, revoked access, and layouts
from 320 px phones to desktop widths.

First install `backend/requirements-dev.txt`, build the frontend with
`npm.cmd run build` from `frontend/`, and install the test browser from
`backend/`:

```powershell
..\.venv\Scripts\python.exe -m playwright install chromium
```

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q --tb=short
..\.venv\Scripts\python.exe -m alembic check
..\.venv\Scripts\python.exe -m app.reviewer_smoke --url http://127.0.0.1:5173
```

The HTTP smoke expects the app and Vite server to be running and creates its
own demo sessions. From `frontend/`:

```powershell
npm.cmd test
npm.cmd run build
```

See the [test guide](docs/testing.md) for setup, coverage, focused commands,
and the separate **paid, opt-in** model-quality examples. No model key is needed
for the default suite. The optional `python -m app.assistant_smoke` command also
makes a live provider request when a server-side key is configured.

## Deployment

The Docker image builds React and serves it alongside FastAPI. The container
runs migrations before starting the API.

- [Render + Neon deployment](docs/render-deployment.md)
- [Deploy this repository to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator)
- [Rancher deployment](docs/deployment.md)
- [Configuration and secrets](docs/configuration.md)
- [CI, migrations, backups and rollback](docs/deployment-operations.md)
- [Contributing](CONTRIBUTING.md)

External checkout, account registration/invitations, and automated demo-data
cleanup are outside the current scope.
