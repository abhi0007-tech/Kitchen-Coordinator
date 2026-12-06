# Historical Phase 1–6 notes

These prior implementation notes are preserved for reference. Start with the current root README for the isolated demo and current checks. The former shared-account sign-in shortcuts have been replaced by Try demo; shared accounts can still be entered manually for local development.

# Kitchen Coordinator

React (JavaScript/JSX), FastAPI, and PostgreSQL. Phase 6 adds a LangGraph
assistant for reviewable household requests, menu suggestions and cook pantry
updates. Phase 5 adds versioned party
review, household spending limits, external purchase recording, partial
deliveries, and actual ingredient usage at meal completion. It reuses the
shared pantry and grocery calculation, menus, recipe scaling, cooking schedule,
household preferences, and attendance calendar from Phases 1–4.
The Phase 1 health check, Vite proxy, shared SQLAlchemy engine, and persistent
PostgreSQL volume are retained.

Phase 1 had no accounts or application tables. This phase adds a minimal
password sign-in, household/cook memberships, diner roster, and explicit demo
seed. Phase 3 reuses these sessions, memberships, rules, and meal records.
Registration, invitations and external checkout remain outside this phase.

## Setup (Windows PowerShell)

Requires Docker Desktop's Linux engine, Python 3.10+, and Node.js 20.19.x or
22.12+. From the repository root:

```powershell
cd 'D:\Home Cook Plan'
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv  # First setup only.
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
docker compose up -d --wait db
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m app.seed
cd ..\frontend
npm.cmd ci
```

The root `.env` is ignored by Git. Both Compose and FastAPI read it; process
environment values take precedence. Defaults: database `kitchen_coordinator`,
user `kitchen`, password `kitchen_local`, PostgreSQL at `127.0.0.1:5432`.
FastAPI runs on the host, so `DATABASE_URL` uses `127.0.0.1`, not `db`.
If changing the database port or credentials, update both Compose settings and
`DATABASE_URL`. Existing volumes retain their initialized database credentials.

Start FastAPI in one terminal:

```powershell
cd 'D:\Home Cook Plan\backend'
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

Start React in another terminal:

```powershell
cd 'D:\Home Cook Plan\frontend'
npm.cmd run dev
```

| URL | Purpose |
| --- | --- |
| http://127.0.0.1:5173 | Household/cook app; `/api` is proxied to FastAPI |
| http://127.0.0.1:8001/docs | Interactive API documentation |
| http://127.0.0.1:8001/api/health | Direct PostgreSQL connection check |
| http://127.0.0.1:5173/api/health | Health check through Vite |

For a phone on the same network, start React with
`npm.cmd run dev -- --host 0.0.0.0`, allow the local firewall prompt, and open
`http://<your-PC-LAN-IP>:5173`. Keep FastAPI and PostgreSQL bound to loopback.
Use the same hostname for sign-in and subsequent requests so cookies match.

## Demo accounts and Friday/Saturday walkthrough

Run `python -m app.seed` using the backend virtual environment as above.
The seed preserves saved plans and edited preferences when rerun; it does not
automatically run at startup. These credentials are for local demonstration:

| Email | Role | Household |
| --- | --- | --- |
| household@kitchen.demo | Household owner/editor (Anita) | Anita's household |
| cook@kitchen.demo | Assigned cook (Priya), menu editor | Anita's household |
| other@kitchen.demo | Household editor (Dev) | Dev's household |

All three use password **`KitchenDemo!2026`**. The sign-in screen's local-demo
shortcuts fill these credentials. Anita, Rahul, Meera, and Arjun normally eat
all three meals. Priya's cook account is separate and is never counted as a
diner. The other household has its own diner and no access to Anita's records.

1. Sign in as `household@kitchen.demo`. In **Meal calendar**, choose Friday
   **2026-12-04**, then **Dinner**. Mark Anita and Rahul as **Eating out**,
   keep guests at 0, and click **Save meal**. Dinner shows **2 portions**;
   breakfast and lunch still show **4** each.
2. Choose Saturday **2026-12-05**, then **Dinner**. Leave everyone at home,
   enter **8** in **Guests in addition to household members**, enable
   **Make this meal a party**, set the serving time to **19:00**, enter
   **Vegetarian** as the meal-specific dietary rule, and save. There is one
   dinner for **12 portions**, at **7:00 PM**, with the Vegetarian rule.
3. Open the app in a private browser window and sign in as `cook@kitchen.demo`.
   Select the same date and dinner. The cook sees the same count, time, and rule.
4. In the household window, change Saturday's guests to **6** and save.
   Click **Refresh plan** in both windows: both show **10 portions**. Reopening
   a saved date/slot loads its current attendance, guests, and party details.
5. Select another meal, enable **Skip this meal**, and save. The cook sees
   **Skipped** and **0 portions** after refreshing. Uncheck it and save to reopen.
6. Sign in as `other@kitchen.demo`. Only Dev's household is listed. Attempts to
   access Anita's household URLs through the API return **404**; cook attendance
   and rule writes return **403**, and unsigned requests return **401**.

**Food preferences** supports add/edit/remove for required or preferred grocery
choices, weekly targets, and religious/dietary rules. Set every day, selected
weekdays, or a specific date and the relevant meal slots. Four example rules
are seeded, including organic vegetables, preferred Amul milk, two
non-vegetarian dinners weekly, and vegetarian Tuesdays. The cook can read all
rules; the calendar also shows those relevant to the selected meal. Weekly
targets remain advisory. Required dietary rules validate the selected recipes;
grocery choices remain available for the later purchasing phase.

## Phase 3: Saturday dinner, recipes, and cooking estimates

For an existing Phase 2 checkout, stop/restart FastAPI after:

```powershell
cd 'D:\Home Cook Plan\backend'
..\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m app.seed
```

The repeatable seed adds five recipes without changing an existing base recipe,
attendance, preference, or saved menu. Dal tadka serves 4 with 200 g dry dal
and takes 10 min prep + 30 min cooking. Jeera rice serves 4 with 300 g uncooked
rice and 2 g cumin and takes 5 min prep + 20 min cooking. Chicken curry,
aloo gobi, and egg bhurji complete the small collection.

1. As **household@kitchen.demo**, open **2026-12-05 / Dinner** in the calendar.
   Set 8 guests, everyone eating at home, serving time **19:00**, party enabled,
   and meal rule **Vegetarian** (or check Vegetarian under Dietary checks).
   Save the meal: **12 portions**.
2. As **cook@kitchen.demo** in a separate/private browser window, open the same
   calendar meal. Under **Menu & ingredients**, add **Dal tadka**, then
   **Jeera rice**, and **Save menu**. Use Earlier/Later to edit the saved order.
   Each dish serves the entire headcount; portions are not divided among dishes.
3. Both accounts' calendar views show **600 g dry dal**, **900 g uncooked rice**,
   and **6 g cumin**. Estimated starts are **5:55 PM** for dal and **6:35 PM**
   for rice, finishing at **7 PM**. Refresh plan to load the other account's edits.
4. As the household, move dinner to **19:30** and save. Refresh as the cook:
   starts move to **6:25 PM** and **7:05 PM**. No menu resave is needed.
5. Change guests from 8 to **6** and save: both views retain the two dishes,
   now for **10**, with **500 g dal**, **750 g rice**, **5 g cumin**. Fractional
   quantities are retained (for example **1.25 g turmeric**). Base recipes stay
   unchanged.
6. As the cook, try to replace the menu with **Chicken curry**. Saving returns
   a dish/rule conflict explaining the vegetarian restriction. The previous
   two-dish menu remains saved. Reset selection to return to it.
7. Open **Today & Tomorrow** and enter **2026-12-04** in **Preview from a
   specific date** to see Friday and Saturday on any day. Friday's two absences
   still produce 2 portions. **Use household today** restores the live dates.
   The household timezone is persisted (demo: **Asia/Kolkata**); dates and
   timestamp displays use that timezone, independently of the browser/host.
8. Skip a meal as the household and refresh as the cook. Its saved menu is
   retained, with 0 portions and **no cooking tasks**. Missing menus show
   **Choose dishes**; missing times request a serving time before scheduling.

Only assigned cooks can change menus. Household users can read menus and change
attendance, serving times, and rules. Changing a rule after menu selection flags
conflicting dishes **Menu needs review**, without silently deleting selections.
Preferred dietary rules and weekly targets are advisory.

Supported explicit dietary checks: vegetarian, vegan, gluten-free, dairy-free,
and nut-free. Simple Phase 2 descriptions such as "Vegetarian" and vegetarian
Tuesdays are also recognized deterministically. For other mandatory dietary
descriptions, select the relevant checkboxes in Food preferences or the meal;
an unrecognized required dietary rule blocks menu saves until a check is chosen.
This is manual tagging and validation, without free-form AI interpretation.

Quantities are computed in FastAPI with decimal arithmetic from current
attendance on each read: base quantity × portions ÷ base servings. Units are
preserved, and decimal quantities are returned as strings. Menus store ordered
recipe IDs on the existing household/date/slot meal, not copied quantities.

Times are **estimates** using prep + cooking minutes per dish, sequentially in
saved order. The backend schedules one cook backwards by serving deadline;
if meal schedules would overlap, an earlier meal finishes sooner and shows an
explanation. All saved household menus participate, so a calendar detail and
Today & Tomorrow agree even across midnight or different date windows.

## Phase 4: pantry checks and shared groceries

Apply the new migration with `python -m alembic upgrade head` from `backend/`
using the virtual environment, then restart FastAPI and React with the commands
above. No new dependencies are needed. Existing recipes, menus, accounts,
attendance, and preferences are preserved.

Shortest path: **Cook Today & Tomorrow → a planned meal's Check ingredients →
Open grocery list**. The household can read the same ingredient/grocery views;
only its assigned cook can save pantry checks, propose purchases, and record
externally placed purchases. Either authorized household role can receive them.

For the fixed Friday/Saturday demo, choose **2026-12-04** in Today & Tomorrow's
date preview, then open Saturday dinner's **Check ingredients**. Both that view
and **Open grocery list** retain **Planning from 2026-12-04 through 2026-12-05**.
The window is visible and editable (1–31 days); viewing only Saturday excludes
Friday's needs, so use the two-day window to reproduce the allocation below.

Use the existing demo accounts and password above. Configure Friday dinner for
2 with **Jeera rice** only; Saturday dinner for 12, at **19:00**, with **Dal tadka**
first and **Jeera rice** second. The cook saves menus; the household edits counts
and times. Friday rice is needed at **18:35 Friday**, Saturday dal at **17:55
Saturday**, and Saturday rice at **18:35 Saturday**.

| Action in the two-day plan | Rice result |
| --- | --- |
| Record **500 g** usable rice | 1,050 g needed; Friday takes 150 g in the plan, leaving 350 g for Saturday; **550 g to buy** |
| In **Purchases & deliveries**, propose and record **300 g** rice due **2026-12-05 17:00**, with its cost (approve spending first if requested) | 300 g covered by on-time orders; **250 g to buy** |
| Correct the same line's ETA to **18:45** | **550 g to buy**; the separate late-delivery section identifies the 300 g line |
| Restore **17:00**, then change Saturday's guests from 8 to 6 | Saturday needs 750 g; **100 g to buy** across the two meals |

Restore Saturday to 8 guests to check dal and cumin. For dal select **Checked
and empty — zero** and save: all **600 g** for Saturday are on the buy list.
Unchecked cumin shows **Needs checking** and its uncovered quantity is
**provisional**. Record **10 g** cumin: Saturday's **6 g** is covered, as is
Friday's 1 g. Repeating a 500 g rice check still means **500 g physically on
hand**, and the same incoming line still contributes at most 300 g.

Each ingredient card shows total needed, covered by confirmed stock, covered
by on-time incoming lines, and remaining to buy. Meal checks show that meal's
share of the shared allocation and retain the window totals. Repeated
ingredients combine by ingredient/unit, with **Which dishes need it, and when?**
showing recipe names, dates, and start-time deadlines. Applicable required and
preferred grocery choices from Food preferences are retained per meal.

Pantry checks replace a household/ingredient/unit balance; they do not add to
it. Unknown is stored as null, distinct from confirmed zero. Last checked is
the last confirmed observation; marking Needs checking clears the usable
quantity while retaining that timestamp. Incoming quantities never become
physical stock through this screen. Order corrections update the same line;
retrying the same entry uses its saved request key to avoid duplicate lines.

Quantities use decimal arithmetic. Compatible units normalize before storage
and allocation (`kg`/`g`/`mg`, `l`/`ml`, and count aliases); fractions remain
intact. The simple ingredient aliases `rice` → `uncooked rice` and `dal` →
`dry dal` match the base recipes. Other names match ignoring case/extra spaces.
Incompatible units stay separate and are flagged for review; there is no
assumed ingredient density or conversion from cups to weight.

FastAPI processes dish needs in scheduled cooking order, allocating confirmed
stock first and then eligible order quantities once, carrying each remainder
forward. ETA must be at or before the **dish start**, not just meal serving
time. Cancelled and unknown-ETA lines receive no credit. With a missing cooking
time, confirmed stock is considered after timed needs, incoming coverage stays
unconfirmed, and the uncovered requirement is provisional. Skipped meals add
no demand. Unplanned meals are listed separately as still needing dishes.

These are planning calculations over the chosen dates and recorded inputs.
Opening, refreshing, or recalculating either screen never changes physical
balances or outstanding order quantities. Use **Recalculate** after edits in
another signed-in window. The planning calculation never consumes stock.
Phase 5 below adds explicit receiving and completion actions that change it.

## Phase 5: shortest approval, delivery, and completion demo

Apply the latest migration with the setup commands above. Existing demo plans,
pantry balances and incoming order IDs are preserved. The existing `household`
membership is the owner/editor role; the `cook` membership proposes plans and
records external purchases. All amounts are **INR**, stored as exact decimal
amounts with two decimal places. The app does not place purchases or take payments.

1. Sign in as **cook@kitchen.demo**. Preview **2026-12-04** in **Today &
   Tomorrow**, then Saturday dinner → **Open party review**. Use the existing
   12-person vegetarian dinner with dal tadka then jeera rice at 19:00.
   In the calendar's **Party review**, set the budget to **3000**. Enter manual
   line price estimates totalling **1800** (for a simple demo, price rice at
   1800 and the other lines at 0). Blank prices remain explicitly missing.
   Click **Save budget & estimates**, then **Submit saved plan for review**.
2. In a separate/private browser window, sign in as **household@kitchen.demo**,
   open **Meal calendar → 2026-12-05 → Dinner**, review the displayed version,
   and **Approve displayed version** for **1800**. Alternatively, use
   **Request changes** with a short note. Change guests from **8 to 12** to
   make 16 diners: the old approval becomes invalid and the screen lists changed
   fields. Restore 8 guests for the rice example, or submit and approve the
   revised plan. A stale owner screen receives HTTP 409 with the current plan.
3. Owner: **Purchases & deliveries → Household spending**; set per-order
   **1000**, weekly **5000**. Cook: **Check ingredients → Open grocery list →
   Purchases & deliveries** retains the Friday/Saturday window. Select shortages,
   enter quantities, external line costs and ETAs, choose Routine or the party,
   and **Check limits & save proposal**. A **900** routine purchase fits; **1001**
   requires an owner exception. Prior committed costs count toward the weekly
   limit. Owner approves the exact proposal when required; cook then clicks
   **Record externally placed purchase**. This creates the incoming lines once.
   Party purchases additionally require a current party approval and must fit
   its approved amount and remaining budget. A changed party needs a new
   review and purchase proposal; recorded purchases remain in history.
4. For the existing rice example, start with **500 g** confirmed rice, **1050 g**
   combined demand and an existing **300 g** order due Saturday at **17:00**:
   **250 g to buy**. Do not create a second copy of that existing order.
   In **Purchases & deliveries → Receive order lines**, enter **200**, leave
   the remainder **Still expected**, and **Confirm delivery**. Stock becomes
   **700 g**, incoming **100 g**, and the buy list stays **250 g**. Then receive
   **0** and choose **Cancel remaining quantity**: **350 g to buy**. Use a new
   confirmation for each genuine delivery; a network retry of the same action
   changes stock only once. Both household roles can confirm arrivals. Check an
   unknown pantry balance first, including zero if empty; receiving never
   silently treats an unknown baseline as zero. Full receipt supports groceries
   brought home immediately. Delayed without an ETA gives no incoming coverage.
5. Cook: return to **Today & Tomorrow → Saturday dinner → Review usage &
   complete meal**. Defaults use the current scaled menu, with combined
   ingredient quantities. Confirm sufficient physical stock using **Check
   ingredients**, or correct actual usage (zero means not used), then
   **Confirm completion & deduct stock**. Insufficient stock identifies each
   ingredient and saves nothing. Success saves usage, deducts stock and completes
   the meal together. Retrying does not deduct again; completed meals have no
   future grocery demand or cooking tasks and cannot be edited. Refresh either
   dashboard to see the same saved result. To repeat the demo after completion,
   plan another Friday/Saturday, such as **2026-12-11/12**.

Review snapshots preserve the exact menu, attendance, rules, serving time,
budget and manually saved shopping estimates. New live deliveries can reduce
shortages without rewriting those estimates or invalidating the purchase that
supplied them. Editing an estimate, budget, menu, attendance, time or applicable
rule requires fresh review. Proposals, owner-approved amounts, party estimates
and recorded actual costs are shown separately. Initial zero spending limits
require owner approval until the owner configures them. A local week runs from
Monday 00:00 to the next Monday in the household timezone. Approved purchase
exceptions still count toward committed spending; cancellations do not imply a
refund, so recorded costs stay committed.

New unpriced writes to the old Phase 4 `POST /orders` route are rejected; use
purchase proposals so limits cannot be bypassed. Existing legacy lines remain
readable and receivable with unknown historical cost clearly identified.
Unknown historical costs make the weekly total incomplete, so new purchases
in that household require an explicit owner spending exception. Priced
purchase history continues to count precisely.
ETA corrections preserve line IDs. Purchased/received quantities use explicit
receipts and remainder cancellations; they cannot be overwritten with the old
quantity correction form. Receipt and completion actions use stable UUIDs and
unique database constraints, under the same household transaction lock used by
plan edits, purchases and pantry checks. Two simultaneous purchases recheck the
weekly commitment before recording. Repeating a pantry check still replaces
the physical balance; it is not a delivery action.

## Phase 6: kitchen requests and reviewable drafts

Install the updated dependencies and migration before restarting the servers:

```powershell
cd 'D:\Home Cook Plan'
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
```

The assistant appears in **Meal calendar** for household requests and the
cook's selected meal, and in **Check ingredients / Groceries** for cook
observations. Messages create a private, persistent draft for that signed-in
user and household. A focused clarification retains the rest of the draft.
The preview shows explicit resolved dates, meal slots, existing/proposed values,
server-calculated portions, ingredients, schedules, grocery coverage and party
approval status. **Edit proposed values** rebuilds the preview without another
model call. **Confirm displayed changes** saves the entire draft atomically;
**Discard draft** changes no kitchen data. **Resume a saved private draft**
restores a pending conversation after refresh.

Relative dates use the household's actual local date when the draft begins,
not the date currently selected for calendar preview. Bare weekday names mean
the upcoming matching weekday (including today). The date anchor remains fixed
during clarification. Use explicit `YYYY-MM-DD` dates or edit the draft whenever
the intended week differs. A draft spans at most 30 days and accepts dates up
to one year ahead or 31 days before its anchor. Meal slots come from explicit
language or the selected meal; missing/ambiguous details prompt a question.

The workflow has three conditional nodes: **Household Request Agent**,
**Meal Planning Agent**, and **Pantry & Grocery Agent**. Pantry-only requests
skip household extraction; menu and pantry steps run only when relevant.
All nodes share one configurable model adapter and produce Pydantic-validated
structured intent. PostgreSQL stores the conversation and proposals; there is
no shared in-memory conversation or external LangGraph checkpointer. The
server resolves names and catalog recipes, validates mandatory dietary rules
and time constraints, and uses the same transaction-neutral services as the
manual calendar, menu, pantry, receipt and party forms. Preview uses a rolled
back savepoint; it never commits kitchen inputs.

Household users retain calendar/attendance permissions and can propose the
party budget alongside a party request. They can view read-only menu
suggestions; the assigned cook still saves menus. Cooks cannot use the
assistant to edit household attendance. AI-proposed party menus do not approve
themselves: material changes invalidate the previous review, and missing
shopping prices remain explicitly unknown. Purchasing still uses Phase 5's
manual proposals, exact INR costs, limits and owner approvals. An assistant
message cannot place or record a new external order.

Configuration is backend-only. In the root ignored `.env`, choose:

```dotenv
AI_MODEL_MODE=provider
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=your-key-here
```

`OPENAI_API_KEY` also works if `LLM_API_KEY` is unset. Configure a model/endpoint
that supports Chat Completions JSON-schema outputs; the adapter validates all
responses again with Pydantic. Keys never go to React. Never use a `VITE_`
prefix for credentials. Provider failures/refusals/timeouts return a safe error,
leave saved kitchen data and existing drafts unchanged, and keep manual forms
available. The HTTP adapter disables redirects, uses bounded timeouts, and
does not pass passwords, cookies or session records to the model.

For the documented offline examples without a provider key, explicitly set
`AI_MODEL_MODE=demo` and restart FastAPI. This uses a small deterministic demo
parser, not an LLM; the screen labels it **Offline demo responses**. Tests also
inject a separate scripted model through `get_ai_model`, while executing the
real LangGraph and real PostgreSQL services. There is no automatic demo fallback
after a live model failure. An optional live smoke with synthetic input and no
kitchen writes is:

```powershell
cd 'D:\Home Cook Plan\backend'
..\.venv\Scripts\python.exe -m app.assistant_smoke
```

Shortest demo (use the existing accounts and `KitchenDemo!2026`):

1. Household → **Meal calendar**, select **Dinner**, enter:
   **“Rahul and I are out Friday dinner. Add eight guests Saturday dinner at
   7 PM, vegetarian, budget ₹3,000.”** Preview Friday **2** and Saturday **12**,
   then confirm once to save both. On a Thursday the dates are the following
   Friday/Saturday; the automated test clock fixes Thursday **2026-12-03**.
   On other days use the explicit dates you want, as shown by the preview.
2. New request: **“Eight people for Saturday dinner.”** Answer **“eight total”**.
   The preview shows **8**, including household members. You can discard it
   to keep the 12-person party, or confirm and change the plan deliberately.
3. Cook → that Saturday meal → **“Suggest a vegetarian menu for 12.”**
   Review the catalog dishes, scaled quantities and sequential time estimates.
   Save, then continue in the existing **Party review** with manual prices and
   owner approval. For a new 12-person dinner at 19:00, dal tadka then jeera rice
   needs **600 g dal, 900 g rice and 6 g cumin**, starting **17:55 / 18:35**.
4. Cook → **Check ingredients** → **“I checked the container and there is
   500 g of rice left.”** Review and confirm: this replaces the shared measured
   balance exactly like the manual check. **“There is 500 rice left”** asks for
   the unit. **“The rice delivery just arrived”** asks for the existing order
   or received quantity, then uses the Phase 5 receipt flow; an unknown baseline
   asks for the measured quantity on hand before that delivery.

**“There's enough rice for tonight”** confirms only that dated dinner's current
ingredient requirement. It never invents an exact balance or leftovers for
another meal. If an older measured balance exists, the preview explicitly
proposes replacing that precision with unknown; edit to a measured check if the
exact value is still current. A changed headcount or recipe requirement marks
the observation **Needs recheck**. A later measured check supersedes meal-only
coverage and resumes normal shared-stock allocation. Completion still requires
confirmed measured stock for actual deductions. Unavailable ingredients can
produce a reviewed replacement dish from the existing recipe collection;
base recipes are never rewritten by an AI suggestion.

Confirmation rechecks household permissions and compares the current kitchen
inputs with the preview fingerprint while holding the household transaction
lock. A stale preview returns HTTP 409 with updated existing/proposed values,
or the new conflicting rule; it requires another review and confirmation.
Stable draft/message keys make retries safe, and concurrent confirmations of a
receipt create one receipt and one stock increase. Discarded drafts cannot be
applied. Conversations cannot be read by the other account in the same
household, or by anyone in another household; saved kitchen plans remain shared.

Implementation references: [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
and [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat).

## Checks

With PostgreSQL running:

```powershell
cd 'D:\Home Cook Plan\backend'
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m alembic check
cd ..\frontend
npm.cmd run build
```

Backend tests use a uniquely named temporary PostgreSQL schema, apply the
migration up/down/up, and roll back each test. They do not reset the demo
household or public tables. The configured database user needs permission to
create schemas (the local Compose user has it). Tests cover both dashboards'
counts, guest replacement, per-meal absences, duplicate absences, skipping,
preference CRUD/schedules, invalid inputs, cook permissions, household
isolation, sign-in/logout, and transaction rollback after a simulated write
failure. `alembic check` checks the deployed schema against the models.

Phase 3 tests additionally cover exact 12/10-person scaling and fractional
quantities, 19:00/19:30 start estimates, menu order/clearing, preserved menus on
validation and database failures, recurring and later rule changes, recipe
seed repeatability, positive base servings, one-cook non-overlap, date previews,
and a controlled UTC clock with household timezone conversion. The migration
round trip runs only in the disposable schema; the public demo is preserved.

Phase 4 tests cover the Friday/Saturday allocation and ETA cases above, shared
meal/list results, confirmed zero vs unknown, repeated checks, read-only
recalculation, unit conversion and incompatible units, fractional stock,
per-dish deadlines, missing times, cancelled/unknown-ETA orders, order retries
and corrections, changed menus/attendance, grocery rule applicability, skipped
meals, unsigned access, and household/role isolation.

Phase 5 tests cover stale and changed party reviews, missing prices and owner
notes, per-order/weekly/party limits, exact monetary amounts and local week
boundaries, idempotent purchase recording, partial/full/delayed/cancelled
deliveries, two equal genuine receipts, receipt retries, inventory failures,
actual usage corrections, completed-demand exclusion, and household/role
isolation. Concurrent submissions use separate PostgreSQL connections and real
commits in the disposable test schema. The public demo remains untouched.

Phase 6 tests use a fixed Thursday clock and scripted structured outputs while
running the real LangGraph. They cover two-meal atomic confirmation, eight-total
clarification, ambiguous names and missing units, retained drafts, menu IDs and
diet/time validation, exact scaling/scheduling, missing prices, manual/AI pantry
equivalence, meal-only coverage and rechecks, existing receipts, substitutions,
stale previews, discard, private conversations, permission changes, simulated
commit failures, retry safety, simultaneous confirmations, provider response
validation, and safe model failure with manual forms still usable. The optional
live-provider smoke reports separately and skips when no key is configured.

With both servers running, the Phase 1 health contract remains:

```powershell
cd 'D:\Home Cook Plan'
curl.exe -i http://127.0.0.1:8001/api/health
curl.exe -i http://127.0.0.1:5173/api/health
docker compose stop db
curl.exe -i http://127.0.0.1:8001/api/health
docker compose up -d --wait db
curl.exe -i http://127.0.0.1:8001/api/health
```

Healthy: HTTP 200, `{"status":"ok","database":"connected"}`. Stopped:
HTTP 503, `{"status":"unavailable","database":"unavailable"}`. Every request
runs `SELECT 1`; connection/query/pool waits are bounded, connections are
released, and raw database errors and URLs are omitted from responses.

## Storage and sessions

Portions are calculated by FastAPI from the meal's usual household diners,
distinct absences, guests, and skipped state. Both roles use the same endpoint.
A unique household/date/slot record and transactional upsert prevent a party
from duplicating a meal. Guest counts replace previous values. Absences are
saved with the meal in one transaction and use household-constrained foreign
keys. Every planning endpoint checks the signed-in user's membership and role.

Passwords use salted PBKDF2 hashes. Sessions expire after seven days; random
session tokens are stored hashed in PostgreSQL and sent in HttpOnly,
SameSite=Strict cookies. Logout revokes the session. Browser writes require
JSON, cross-site browser writes are rejected, and private responses are not
cached. Set `COOKIE_SECURE=true` when serving over HTTPS. The Vite proxy is for
local development; production needs same-origin `/api` routing.

Stop app servers with Ctrl+C. From the repository root, `docker compose stop db`
preserves `kitchen-coordinator_postgres_data`. `docker compose down` also keeps
it; do not pass `-v` or `--volumes` when retaining data.
