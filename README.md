# Kitchen Coordinator

[Live app](https://kitchen-coordinator-demo.onrender.com) ·
[Two-minute walkthrough](docs/reviewer-walkthrough.md)

A household chooses meals. Its assigned cook sees what to prepare, for how many
people, and when. Built with **React (JavaScript), FastAPI, PostgreSQL, and LangGraph**.

[Try the demo](#try-the-demo) · [Run locally](#run-locally) ·
[Deploy to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator)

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
5. On the cook's meal card, **Mark as prepared** saves its status. Retrying the
   action does not record preparation or deduct ingredients twice.

Demo assistant responses are labelled offline examples, not a live provider
test. Each session persists across refresh and is isolated from other sessions.
Use a fresh demo when repeating the starting grocery totals.

## What the AI and backend do

LangGraph routes a message through household-request extraction, catalog menu
planning and, for retained advanced APIs, pantry interpretation. Pydantic validates
the output. The LLM receives the relevant household context and eligible recipes;
provider credentials and calls stay on the server. It cannot place orders.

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

## Code map

- [Household and cook home](frontend/src/features/meal-planning/HouseholdHome.jsx)
- [Dish choices](frontend/src/features/meal-planning/MealChoices.jsx)
- [Grocery requirements](frontend/src/features/groceries/GroceryRequirements.jsx)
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
runs migrations before starting the API.

- [Render + Neon deployment](docs/render-deployment.md)
- [Deploy this repository to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator)
- [Rancher deployment](docs/deployment.md)
- [Configuration and secrets](docs/configuration.md)
- [CI, migrations, backups and rollback](docs/deployment-operations.md)
- [Contributing](CONTRIBUTING.md)

External checkout, account registration/invitations, and automated demo-data
cleanup are outside the current scope.
