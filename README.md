# Kitchen Coordinator

[Live app](https://kitchen-coordinator-demo.onrender.com) ·
[Two-minute walkthrough](docs/reviewer-walkthrough.md)

A household chooses meals. Its assigned cook sees what to prepare, for how many
people, and when. Built with **React (JavaScript), FastAPI, PostgreSQL, and LangGraph**.

[Try the demo](#try-the-demo) · [Run locally](#run-locally) ·
[Deploy to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator)

## Problem

Meal choices, attendance changes and grocery requests often get scattered across
messages. Kitchen Coordinator gives a household and its assigned cook one saved
plan, with explicit confirmations and shared ingredient requirements.

## The everyday flow

- **Household — Home, Calendar, My Cook, Settings.** Home opens today's breakfast,
  lunch and dinner, with a Tomorrow switch. Choose dishes manually or request
  three personalized ideas, then select one to confirm. Toggle individual
  attendance; zero diners skips the meal. Calendar offers a monthly overview,
  meal events and the existing weekly planner. My Cook holds grocery approvals,
  purchase status and party estimates. Settings holds members, food rules,
  default serving times and external shopping responsibility.
- **Cook: Home, Upcoming, Groceries, Requests, Settings.** See confirmed dishes,
  portions, serving times and dietary instructions. Check ingredients per meal,
  start cooking and mark completed. Groceries shares shortages, priced approval
  requests, external purchase records and receipts. Upcoming covers the next
  seven days; Requests holds household updates. Settings shows the profile and
  connected households. The assigned shopper (household or cook) confirms purchases
  after approval; receipts remain a separate cook action.
- **One assistant.** Messages become structured proposals. Clarify ambiguous
  details, adjust the draft, and confirm before anything changes. The household
  can also request, edit and confirm a seasonal Indian week from Calendar →
  Weekly meal plan. Offline demo ideas are explicitly labelled.

Full pantry inventory stays hidden. Cook Groceries provides meal ingredient checks,
shopping requests and receipts; party purchase corrections stay in its advanced
section. My Cook handles household approvals and purchases assigned to the household.
The API rechecks the assigned shopper when recording a purchase. No external checkout
is performed. Cook leave/replacement requests and assignment management are not implemented.

AI planning uses attending members, additional guests, applicable dietary/allergy
checks, household preferences and occasion context. Cook capability profiles are
not currently stored, so recommendations do not assume them.

## Try the demo

### Submission scenario: three members

Start the app, open `/?demo=submission` in a **fresh private browser window**, and
select **Try demo**. Locally use http://127.0.0.1:5173/?demo=submission. Once this
checkout is deployed, the same query works on the live app URL above.

Each new session seeds only its own household:

- Anita, Rahul and Meera, with connected cook Priya; the cook is not a diner.
- Planned breakfast and dinner; lunch has no menu yet.
- Rahul skips today's dinner, leaving two servings.
- One pending grocery request for 300 g dal at a quoted INR 90.
- An upcoming Saturday vegetarian birthday dinner for Meera, with three extra
  guests: six servings of dal tadka and jeera rice. Dates are shown explicitly.

Review the grocery request in **My Cook**. Switch to **Cook**, open **Groceries**
and record the externally placed purchase, then its receipt. Open Saturday for
the birthday menu and scaled quantities. Refresh either role to check persistence.
The same session resumes without reseeding. Separate private sessions get different
households; the fixture never edits real users or the existing standard demo.

### Original four-member allocation walkthrough

1. Select **Try demo** at the lower right of the sign-in page, then **Open Saturday**.
   Every session gets its own four-person household and assigned cook. The
   scenario dates are shown explicitly; the production calendar uses real local dates.
2. Under **Ask your kitchen assistant**, select **Use Saturday example → Review
   request**. Check **12 diners**, vegetarian dinner at 7 PM, dal tadka and jeera
   rice. **Confirm displayed changes** saves the meal and dishes together.
3. Switch to **Cook**. Open Saturday to see the confirmed meal. Cooking details
   show **600 g dal and 900 g rice**. **Groceries** shows **250 g rice to buy**,
   after Friday's 150 g demand, 500 g recorded stock and a 300 g on-time delivery.
4. Switch to **Household → Open Saturday → Dinner → People & dietary needs**.
   Change additional guests from eight to six and save. The cook sees **10 people**,
   **750 g Saturday rice**, and **100 g rice to buy** after refresh.
5. On the cook's meal card, **Mark completed** saves its status. Retrying the
   action does not record preparation or deduct ingredients twice.

Demo assistant responses are labelled offline examples, not a live provider
test. Each session persists across refresh and is isolated from other sessions.
Use a fresh demo when repeating the starting grocery totals.

## What the AI and backend do

LangGraph routes a message through household-request extraction, catalog menu
planning and, for retained advanced APIs, pantry interpretation. Pydantic validates
the output. The LLM receives the relevant household context and eligible recipes;
provider credentials and calls stay on the server. It cannot place orders.

The editable Indian catalog contains 31 dishes, including 12 breakfast choices.
**Suggest 3 dishes** offers alternatives for the selected meal; selecting one
confirms it. **Refresh suggestions** requests another response (a live model may
repeat good matches). Recommendations receive attending members, applicable
dietary rules and preferences, available preparation time, relevant pantry data,
North India seasonal hints and the previous seven days of that meal slot's menus.
Hard rules and meal suitability filter candidates before the model sees them;
season and variety are advisory. Seasonal hints are approximate, not live market
data. Startup inserts missing catalog recipes without rewriting existing ones.
Demo mode stays labelled as offline examples; set `DEMO_AI_MODE=provider` with
server-side provider settings to use the live model in demo sessions.
See the [assistant use-case guide](docs/menu-suggestions.md#entry-points-and-supported-requests)
for examples, confirmation behavior, offline limitations and verification.

FastAPI verifies active membership, dietary rules and record revisions. It owns
headcounts, scaling, one-cook preparation schedules, stock/order allocation and
spending approval checks. A preview alone changes no confirmed kitchen data.
Household-confirmed menus use the same writer as the cook and AI workflows.

Marking a meal prepared records **estimated usage from its saved recipes**.
Known sufficient balances are reduced once. Unknown balances remain unknown;
an insufficient recorded balance becomes unknown rather than inventing stock.
The retained strict completion API still requires reviewed measured usage.
External purchases and partial receipts remain manual records of actions made
elsewhere, with existing approval and retry protections.

## Technology and architecture

| Layer | Implementation |
| --- | --- |
| Browser | React, JavaScript/JSX and Vite; shared relative `/api` client |
| API | FastAPI, Pydantic, SQLAlchemy and psycopg |
| Persistence | PostgreSQL and versioned Alembic migrations |
| Agent workflow | LangGraph with one configurable OpenAI-compatible provider |
| Hosting | One Docker web service on Render; PostgreSQL on Neon |

```mermaid
flowchart LR
  Browser[React: household and cook] -->|same-origin JSON and session cookie| API[FastAPI]
  API --> Services[Permissions and deterministic kitchen services]
  Services --> DB[(PostgreSQL)]
  API --> Graph[LangGraph proposal workflow]
  Graph --> LLM[Server-side LLM provider]
  Graph --> Services
```

The graph extracts a household request, plans a catalog menu, or interprets a cook
pantry observation as needed. Structured proposals are validated, previewed and
confirmed before existing domain services save them. Drafts belong to their author
and household. The API owns strict diet checks, arithmetic, allocation and approval
transitions; the model has no external checkout or unrestricted database tool.
Demo responses use a labelled deterministic model. No worker is needed by the
implemented synchronous workflow. Registration, invitations, leave requests,
recipe generation, payments and automated external purchasing are not implemented.

## Code map

- [Household home](frontend/src/features/meal-planning/HouseholdHome.jsx)
- [Cook home](frontend/src/features/cook-schedule/CookHome.jsx)
- [Dish choices](frontend/src/features/meal-planning/MealChoices.jsx)
- [Cook groceries and approvals](frontend/src/features/groceries/CookGroceries.jsx)
- [Household menu confirmation](backend/app/features/recipes/selection.py)
- [Shared completion logic](backend/app/features/meal_planning/completion.py)
- [Agent prompts](backend/app/ai/prompts.py) and [weekly prompt](backend/app/ai/weekly.py)
- [Permissions](docs/authorization.md), [configuration](docs/configuration.md),
  [deployment](docs/deployment.md) and [walkthrough](docs/reviewer-walkthrough.md)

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
runs advisory-locked migrations before starting the API. `render.yaml` uses the
root Dockerfile/context, port 10000, secure cookies, `/api/ready`, and automatic
deploys disabled. These fields match the [Render Blueprint reference](https://render.com/docs/blueprint-spec).

After approval to publish and deploy:

1. Select the branch containing this reviewed version in the existing Render service.
2. Back up PostgreSQL. Set `DATABASE_URL` privately with Neon TLS parameters;
   keep `COOKIE_SECURE=true` and `MIGRATE_ON_STARTUP=true`.
3. Keep Docker Command blank (`python -m app.serve` comes from the image).
   Leave automatic deployment off and trigger a manual deploy.
4. Wait for `/api/ready` to return 200, then verify the root app and a fresh
   `/?demo=submission` session, both roles, saved edits and grocery approvals.

For live AI, set `LLM_API_KEY`, `LLM_BASE_URL` and `LLM_MODEL` only in Render's
server-side settings: `LLM_BASE_URL=https://api.groq.com/openai/v1` and
`LLM_MODEL=openai/gpt-oss-120b`; store the Groq key privately as `LLM_API_KEY`.
Update existing environment overrides: changing the code default alone does not
replace an older Render model setting. `AI_MODEL_MODE=provider` enables live AI
for normal accounts; set `DEMO_AI_MODE=provider` explicitly for live demo sessions.
The default demo remains labelled offline (`DEMO_AI_MODE=demo`) and needs no key.
No cloud settings have been changed by this preparation.
Use the operations guide below for migration locking, backups and schema-compatible rollback.

- [Render + Neon deployment](docs/render-deployment.md)
- [Deploy this repository to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator)
- [Rancher deployment](docs/deployment.md)
- [Configuration and secrets](docs/configuration.md)
- [CI, migrations, backups and rollback](docs/deployment-operations.md)
- [Contributing](CONTRIBUTING.md)

External checkout, account registration/invitations, and automated demo-data
cleanup are outside the current scope.


## AI submission validation

The configurable submission model is **Groq `openai/gpt-oss-120b`**. LangGraph
extracts requests and proposes catalog dishes; FastAPI checks permissions, hard
dietary rules, portions, ingredient scaling, schedules and grocery coverage.
A dietary instruction creates a rule preview; a recommendation proposes dishes.
Confirmation is required for saved changes. Organic sourcing and live seasonal
availability are not verified; suggestion explanations say so.

In the isolated live comparison, 120b passed **9/10** scenarios versus **5/10**
for 20b. The formerly failed vegan-rule case passed after the routing correction
with one real 120b extraction call, no planning call and no write before
confirmation. These are small samples, not a reliability guarantee. See
[benchmark results and limitations](docs/ai-benchmark.md).

Provider timeouts, malformed output and rate limits leave saved kitchen data
unchanged. Manual dish selection remains available. Retries are bounded to one
and share the original request deadline; long provider delays are returned to
the user instead of blocking the API. Unit/CI tests use fake providers; paid
quality checks remain opt-in.


## Repeatable agent evaluations

The separate [Kitchen agent evaluation framework](evaluations/kitchen/README.md)
contains 30 synthetic scenarios and deterministic safety/task evaluators.
Live runs use the existing agent with real Groq calls in a guarded local
`kc_eval_*` PostgreSQL database. They produce JSON evidence and a Markdown report;
production records are never used. A separate optional rubric call evaluates
subjective menu variety.

From the repository root, run offline scoring tests with:

```powershell
.venv/Scripts/python.exe -m pytest evaluations/kitchen/tests -q
```

After setting `EVAL_DATABASE_URL` to a dedicated local evaluation database and
supplying the existing server-side provider key, explicitly opt in to paid calls:

```powershell
.venv/Scripts/python.exe -m evaluations.kitchen.run --live --model openai/gpt-oss-120b --judge --timeout-seconds 60 --output .local/evaluations/baseline
.venv/Scripts/python.exe -m evaluations.kitchen.run --live --model openai/gpt-oss-120b --judge --timeout-seconds 60 --output .local/evaluations/revised --compare .local/evaluations/baseline/results.json
```

Establish the baseline before editing the agent. Keep the dataset, evaluator and
model settings unchanged for the repeat. Infrastructure failures and subjective
judge scores are reported separately from deterministic agent correctness.
See the framework guide for exact disposable-database setup and limitations.
Measured baseline/repeat findings and evidence locations are documented in
[the evaluation report](docs/agent-evaluation.md). Provider failures are reported
separately; this benchmark does not guarantee every assistant request succeeds.
