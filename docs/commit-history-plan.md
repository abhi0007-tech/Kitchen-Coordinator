# Plan to split the existing large commits

Status: **plan only**. The published application history has not been replaced.
The requested step-by-step workflow is now recorded in `CONTRIBUTING.md` and
`AGENTS.md`. This plan reconstructs reviewable feature snapshots on a separate
branch; it does not claim those snapshots were committed during development.

## What exists

The application history inspected before the workflow documentation was added:

| Commit | Actual scope | Treatment |
| --- | --- | --- |
| `356ea83` | Initial README only | Keep as the common starting commit |
| `fb70d03` | 82 files: Phases 1–7, tests, UI, deployment, and documentation | Reconstruct the feature steps below |
| `d53dfe2` | README, Render guide, and Blueprint deployment shortcut | Replay as one cohesive change |
| `c697f1e` | 30 files: demo extraction, button placement, and documentation | Split backend refactor, frontend refactor, layout, and documentation |
| `d507cbd` | 28 files: server settings, frontend configuration, security exclusions, tests, and documentation | Split into five steps below |

These are observed commits, not seven pre-existing phase commits. Migration
files preserve useful feature boundaries, but the initial bulk upload does not
contain a tested source snapshot for each earlier phase. Reconstructing those
intermediate states requires code edits and verification, not just assigning
whole files to new commits.

## Preparation

1. Use a **separate clone** for reconstruction. The current project directory
   is a working source folder without a local `.git` directory; preserve it.
2. Fetch the current remote head. Save that exact commit under a backup branch
   such as `backup/pre-history-split-YYYYMMDD` before reconstructing anything.
   Record its full SHA and tree SHA. Include any newer work added since this
   plan was written.
3. Create `review/history-split` from `356ea83`. Keep the current `main` branch
   and the original commit objects intact.
4. Treat the original commits as read-only source references. Use an isolated
   PostgreSQL test database/schema and fake model providers. Do not run reverse
   migrations against a deployed database or commit local credentials.

## A. Reconstruct the initial 82-file implementation

Each row is one intended commit, with its own runnable result. Keep its focused
tests with the implementation. Split a row further only if both parts remain
independently understandable and runnable.

| Order | Proposed commit | Main boundaries |
| --- | --- | --- |
| 1 | `build: bootstrap React, FastAPI, and local PostgreSQL` | Vite/JSX startup, connection-status UI, npm lockfile, Python dependencies, shared engine, `/api/health`, Compose volume, environment examples, ignore rules, Alembic setup; no application tables yet |
| 2 | `feat(api): add household sign-in, food rules, and meal attendance` | Household/user/membership/session/diner/rule/calendar models; `auth.py`; the attendance and rule portions of `planning.py` / `schemas.py`; legacy seed; migration `50669bd15888`; applicable `test_planning.py` coverage |
| 3 | `feat(frontend): add sign-in, preferences, and meal calendar` | `SignIn.jsx`, `FoodPreferences.jsx`, `MealCalendar.jsx`, shared API client, and only the navigation/styles required for these screens |
| 4 | `feat(api): add recipes, dietary validation, scaling, and cooking times` | `recipes.py`, `menu.py`, menu/schedule portions of planning/models/schemas, migration `ec39c21633c8`, recipe seeds, applicable `test_menus.py` coverage |
| 5 | `feat(frontend): add menu editing and Today & Tomorrow` | `MealMenu.jsx`, `DietaryChecks.jsx`, `TodayTomorrow.jsx`, calendar menu display and navigation |
| 6 | `feat(api): calculate shared pantry and incoming-order coverage` | `ingredients.py`, `grocery_calculation.py`, `grocery_schemas.py`, `groceries.py`, stock/order models, migration `ea761e2fd0b5`, applicable `test_groceries.py` coverage |
| 7 | `feat(frontend): add ingredient checks and shared groceries` | `Groceries.jsx`, meal-to-ingredient navigation, pantry checks, external-order correction UI |
| 8 | `feat(api): add party approval, purchasing, receipts, and completion` | `purchasing.py`, `purchasing_schemas.py`, transaction/idempotency logic, related model/planning/grocery changes, migration `39770eba4d4a`, `test_purchasing.py` |
| 9 | `feat(frontend): add party review, deliveries, and meal completion` | `PartyReview.jsx`, `Purchases.jsx`, `MealCompletion.jsx`, related meal and grocery integration |
| 10 | `feat(api): add LangGraph drafts, clarification, and confirmation` | `assistant*.py`, `coverage.py`, meal-only coverage integration, draft/coverage models, migration `063edbc9c4b0`, fake-model workflow tests and optional live-smoke command |
| 11 | `feat(frontend): add assistant preview, clarification, and confirmation` | `AssistantPanel.jsx` and its calendar, meal, and pantry integration |
| 12 | `feat(demo): add isolated household and cook sessions` | The original `demo.py`, `DemoSession`, migration `46c0f55abcde`, isolated seed, auth/assistant hooks, HTTP reviewer smoke, `test_demo.py` |
| 13 | `feat(frontend): add demo entry and two-role scenario shortcuts` | Original inline demo entry, banner, role switching, scenario navigation, and example messages, before the later extraction |
| 14 | `build: package the app and prepare Rancher deployment` | Dockerfile, migration/start entry point, built-frontend serving, Rancher manifests/script, and matching deployment instructions |
| 15 | `build(render): add the free single-origin service blueprint` | Original `render.yaml` and its matching Render setup instructions |
| 16 | `docs: document the verified workflow and reviewer walkthrough` | README, Phase 1–6 notes, and the walkthrough shot list; report only checks actually performed |

The migration dependency order is:

```text
50669bd15888 -> ec39c21633c8 -> ea761e2fd0b5
             -> 39770eba4d4a -> 063edbc9c4b0 -> 46c0f55abcde
```

**Shared-file reconstruction:** `models.py`, `schemas.py`, `planning.py`,
`main.py`, the seed, test fixtures, `App.jsx`, the calendar, and styles contain
changes from multiple phases. Stage the relevant classes/functions/imports at
each step, rather than copying their final contents into an early commit.
For example, early planning must not import recipes before step 4, and early
groceries must not import the Phase 6 coverage module before step 10. Add later
tests and fixture dependencies with the feature they exercise. Each intermediate
entry point and test selection must refer only to code introduced so far.

At the end of step 16, the complete source tree must exactly equal the original
`fb70d03` tree. Then replay `d53dfe2` without changing its source content, and
verify that checkpoint against its original tree too.

## B. Split the demo extraction (`c697f1e`)

1. `refactor(demo): extract backend sessions, seeds, and offline model` — move
   the backend implementation into `app/demo/`; update auth/assistant imports,
   model registration, Alembic metadata imports, tests, and compatibility CLI
   wrappers together. Keep the current demo UI intact during this step.
2. `refactor(frontend): extract demo components and navigation` — introduce
   `src/demo/`, update screen imports and callbacks, and move demo styles while
   preserving the existing above-form button placement and appearance.
3. `fix(frontend): move Try demo below the sign-in form` — move the component
   below the form, make it a secondary option, and update its spacing/copy.
4. `docs: explain the separated demo modules and entry location` — replay the
   matching README changes.

The final tree must equal `c697f1e`. Steps 2 and 3 need deliberate JSX/CSS hunk
splitting; using the final extracted component and styles in step 2 would also
apply part of the layout change prematurely.

## C. Split configuration and secret handling (`d507cbd`)

1. `build(security): exclude nested environment files from Git and Docker` —
   `.gitignore` and `.dockerignore`, retaining `.env.example` exceptions.
2. `feat(config): centralize and validate backend runtime settings` —
   `config.py`, all backend consumers, safe migration errors, `backend/.env.example`,
   the root example update, fake-key fixture, and configuration tests. Update
   every consumer in the same commit so removal of the old constant cannot
   break imports. Preserve optional-assistant/manual-form behavior.
3. `feat(frontend): configure and validate the public API base` — API-base
   helper/client, Vite allowlist, `frontend/.env.example`, npm test command, and
   the frontend regression tests.
4. `build(docker): pass the public API base during frontend compilation` — the
   Dockerfile's public build argument; never add server secrets as build arguments.
5. `docs(config): explain local and hosted secret injection` — configuration
   guide and README/Render-guide links.

The final tree must equal `d507cbd`. Replay the subsequent workflow/plan-only
documentation commits and any newly published work after that checkpoint.

## Verification and review

- At each backend step, run the relevant available tests against an isolated
  PostgreSQL schema. Check the migration chain up/down/up only in that schema.
- At each frontend step, build it. Run `npm.cmd test` once the test script has
  been introduced; do not require a command before its commit exists.
- At each checkpoint, compare the reconstructed tree to its original reference
  with `git diff --exit-code ORIGINAL_SHA RECONSTRUCTED_SHA`. Exact equality,
  including migration contents and the lockfile, is required before continuing.
- On the completed candidate, run the full backend suite, frontend tests/build,
  dummy-settings startup checks, and HTTP reviewer journey. Keep paid provider
  calls separate and explicitly requested. Check that no real environment files
  or credentials entered any candidate commit.
- Compare the final candidate tree to the saved published tip, including the
  new workflow/plan docs and any concurrent work. The expected source diff is
  empty: this operation changes commit organization, not application behavior.
- Publish `review/history-split` normally for review. Report the ordered commit
  links and actual checks. Use real commit times and clearly label the branch
  as reconstructed history.

Keeping the candidate branch leaves `main` untouched. Replacing `main` would
change published commit IDs and requires separate explicit authorization after
review. Merging the candidate into the old history would retain the original
bulk commits and therefore would not replace them with a clean linear history.
No replacement, force push, credential revocation, or database data change is
part of preparing this plan.
