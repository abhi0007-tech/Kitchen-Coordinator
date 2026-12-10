# Tests and model evaluation

The default suite uses pytest, HTTPX fake transports, Node's test runner, and
Playwright for Chromium. It needs local PostgreSQL, but no LLM key or internet
connection once dependencies and the test browser have been installed. Real
provider HTTP is blocked in default tests; browser requests stay on the local
test server. The four paid evaluation cases are skipped unless explicitly enabled.

The [PR workflow](../.github/workflows/ci.yaml) uses Linux/Python 3.12 hash locks
and a disposable PostgreSQL service, and also builds/smoke-tests the production
image. See [deployment operations](deployment-operations.md) for that command
and lock regeneration. The Windows setup below retains its existing input files.

## Setup and full suite

Use the [local environment setup](../README.md#run-locally) first, with
`DATABASE_URL` pointing to the local Compose database. From the repository root:

```powershell
docker compose up -d --wait db
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
cd frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
cd ..\backend
..\.venv\Scripts\python.exe -m pytest -q --tb=short
```

Dependency/browser installation needs network access. Running tests does not.
The browser tests fail with a setup message if the frontend build or Chromium
is missing; they do not silently skip the main journey. An installed Edge can
be used instead by setting `$env:KC_BROWSER_CHANNEL='msedge'`.

No manually started app is needed. Browser fixtures start the actual
`app.main:app` on a dynamically bound loopback port and serve Vite's production
build. Database dependencies point to the disposable schema. They inject a fixed
Thursday clock, December 3, 2026; the scenario is Saturday, December 5. Real
authentication and production routers/services remain in use. No test-only
production endpoints or mocked API responses are added.

Each pytest session creates a unique `kc_test_<uuid>` schema, runs Alembic
up/down/up, seeds synthetic records, and drops only that schema at teardown.
Most API tests use savepoints. Browser and concurrency tests use separate
connections and real commits inside that same disposable schema. They do not
modify the public demo household or delete the database volume.

## Main browser journey

`backend/tests/browser/test_journey.py` signs in a synthetic owner and assigned
cook in independent cookie jars, using a 390 × 844 viewport. It uses manual
recipe selection, which remains usable without a provider.

| Step | Assertion through React and FastAPI |
| --- | --- |
| Owner saves Saturday dinner | Four household diners + eight guests, vegetarian, 7 PM, one party meal |
| Cook opens schedule | Correct household, Saturday dinner, vegetarian rule, 12 portions |
| Cook selects jeera rice | 900 g rice for 12; server computes scaling and cooking estimates |
| Cook checks pantry | 250 g replaces the shared balance; shortage is 650 g, including after recalculation/repeated check |
| Party and purchase reviews | Cook submits estimates; owner approves the party and exact purchase spending |
| External purchase is recorded | 650 g incoming rice; replaying the same record request leaves one order line |
| Owner changes guests to six | Cook refreshes and sees 10 portions and 750 g demand; 500 g of the incoming order covers the need after stock |
| History remains traceable | Original 650 g purchase and outstanding quantity remain intact; future allocation does not rewrite history |

This isolated browser scenario has no Friday demand or pre-existing delivery.
The separate Friday/Saturday allocation test still checks 150 g + 900 g demand,
500 g stock and 300 g on-time incoming supply, producing 250 g to buy, then
100 g after the attendance edit. The isolated 200 g/base-four recipe acceptance
case also remains covered: 600 g required, 250 g stock, 350 g shortage.

A browser test revokes the cook's assignment while their schedule is
open, verifies a new request is denied, checks that returning focus clears the
household data, and confirms the owner's access remains valid. These are
browser-emulated phone checks, not physical-device tests.

Another browser test resizes the purchase date controls from 320 to 820 px.
It covers the native date-input overflow found when introducing Linux CI.

The Start here test checks role-specific orientation, navigation to the meal
form and schedule, secondary tools, and widths from 320 to 1280 px. Optional
assistant controls remain expandable while the manual form stays usable.

`tests/browser/test_guided_demo.py` exercises the separate, four-step demo UI
using the explicit offline `DemoModel` and real LangGraph workflow. It verifies
that previewing leaves four saved diners, confirmation saves twelve, the cook
saves dal and rice, and the shared rice shortage changes from 250 g to 100 g
after the guest edit. It also checks tour-step/session persistence, automatic
demo role switching, pantry disclosure controls, and a second isolated session.
Both the scenario clock and authentication clock are fixed in browser tests;
the demo login cannot expire because the test date is in the past. Production
authentication and the production calendar clock are unchanged.

## Focused coverage

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/browser tests/test_workflow_regressions.py -q --tb=short
..\.venv\Scripts\python.exe -m pytest tests/evaluations -q --tb=short
```

| Risk | Tests |
| --- | --- |
| Away day | `test_workflow_regressions.py`: one draft saves breakfast/lunch/dinner absences together; duplicates subtract once and Saturday remains unchanged |
| Advisory preference | Weekly non-vegetarian target and preferred organic rice do not override the hard vegetarian party rule |
| Incompatible units | A purchased/received cups quantity stays separate from measured grams, needs review, and cannot cover gram demand |
| Invalid AI suggestion | Unknown catalog ID leaves meals, stock, orders and purchase history unchanged; manual menu save still works |
| Concurrent duplicate purchase | Two PostgreSQL connections submit the same proposal and record it simultaneously; one proposal and one supply line result |
| Competing writes and inventory | Existing purchasing/revision tests cover weekly-budget races, duplicate receipts, stale owner/cook edits and atomic inventory rollback |
| Permissions and AI failures | Existing authorization/assistant/limit tests cover two-household isolation, nested IDs, assignment revocation, failed providers and stale confirmations |

An away day is represented by absences on each meal. There is no dedicated
one-click whole-day-away form; the test uses the existing multi-meal AI draft
with a fake structured extraction and one atomic confirmation. It does not
claim to measure a real model's understanding of that phrase.

## Paid model-quality examples: explicit opt-in

Edit `backend/tests/evaluations/menu_cases.json` when prompts change. The four
examples cover vegetarian-only meals, confirmed empty stock, ambiguous
preferences, and a time constraint with no matching recipe. Each includes a
human-review question. Offline replays verify the examples and backend
guardrails; their success is not evidence of real-model quality.

To evaluate the configured real provider, supply its server-side `LLM_API_KEY`
(or supported `OPENAI_API_KEY` alias), `LLM_BASE_URL`, and `LLM_MODEL` through
the [private backend configuration](configuration.md). Then, from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/evaluations -m live_model --live-model-evals -v -s
```

This command can cost money. It runs four examples through the real LangGraph
and FastAPI draft endpoints using synthetic PostgreSQL data. Calls retain the
configured provider timeouts, output limits, bounded retries and usage limits.
It requires a key and does not silently substitute a fake model. `-m live_model`
alone is insufficient to enable paid calls.

The evaluations check catalog IDs, mandatory diet, server-scaled quantities,
scheduling, visible missing prices, clarification, and unchanged saved kitchen
inputs. They never confirm drafts or place external orders. Provider telemetry
reports model, duration and usage where supplied; printed reasons/questions are
synthetic examples for human review. Inspect the explanation against each
case's review question rather than treating deterministic assertions as a
complete quality score. No live provider evaluation was run for this change.

## Weekly menus

`tests/test_weekly_plan.py` exercises the one-node LangGraph planner with fake
outputs: 21-meal previews, atomic confirmation, safe retries, editable drafts,
stale attendance and dietary rules, saved/skipped meals, advisory preferences,
invalid catalog IDs, household isolation, revocation, and provider failure.
The authorization route matrix includes every weekly endpoint.

`tests/browser/test_weekly_plan_journey.py` uses the built React app and FastAPI to edit
and confirm a week, refresh both identities, and verify Saturday scaling from
12 to 10 diners. The demo browser tests also verify that labelled sample dishes
and discarded weekly drafts create no saved demand, while the separate guided
party journey still produces the original 250 g → 100 g rice calculation.
The weekly layout is checked at 320, 390, 820, and 1280 px in Chromium. These
checks use fake/offline models; they do not measure live-model quality.

## Today-first meal presentation

`tests/browser/test_daily_plan.py` uses the real schedule, meal, menu, and
meal-specific ingredient endpoints. It verifies both roles on a normal day, one
pending lunch menu, lunch marked as eating out through the household form, and
a vegetarian dinner party for twelve. Phone checks ensure real dish information
appears in the first viewport. It also checks keyboard focus, selected-date
preservation when returning from meal details, named ingredient shortages,
dietary errors beside the conflicting selection, and separate retry states for
failed day, week, and ingredient requests. No provider call is involved.

New isolated demo sessions seed editable menus for the actual local today.
`tests/test_demo.py` covers Thursday and Friday starts, resume without reseeding,
and the unchanged Friday rice demand. The full guided browser tour continues
to check Saturday scaling and the 250 g to 100 g rice shopping change.
