# Household authorization

The existing database has two membership roles: `household` and `cook`. There
is no separate owner, administrator, or global cook role. The existing UI calls
household decisions “owner approval”; any current `household` member has that
permission. A cook can have a different assignment in each household.

## API permissions (including retained advanced features)

Every allowed action below also requires a current membership in the selected
household. “No” means HTTP 403 for a member with the wrong role. A missing or
ended membership returns HTTP 404 without revealing household existence.

| Action | Household member | Assigned cook |
| --- | --- | --- |
| Read preferences, meals, headcounts and schedule | Yes | Yes |
| Add, edit or delete household food preferences | Yes | No |
| Edit attendance, away diners, guests, serving time or dietary rules | Yes | No |
| Read the shared recipe catalog and saved menu | Yes | Yes |
| Use the legacy menu editor to save, reorder or clear dishes | No | Yes |
| Confirm selected dishes through the household selection endpoint | Yes | No |
| Generate, edit and confirm a private weekly menu draft | Yes | Yes |
| Read pantry, ingredient coverage and grocery shortages | Yes | Yes |
| Record measured pantry stock or needs-check status | No | Yes |
| Correct incoming order quantities/status/ETA | No | Yes |
| Propose an external purchase | No | Yes |
| Confirm an external purchase after approval | If assigned purchaser | If assigned purchaser |
| Edit party shopping estimates/budget and submit for review | No | Yes |
| Set a party budget through a confirmed household AI/calendar request | Yes | No |
| Approve a party or purchase; change spending limits | Yes | No |
| Record a manual partial delivery or cancel its remainder | Yes | Yes |
| Complete a meal and deduct reviewed ingredient usage | No | Yes |
| Mark prepared using estimated recipe usage | No | Yes |
| Request and confirm AI menu suggestions | Yes | Yes |
| Confirm AI attendance/party changes | Yes | No |
| Confirm AI pantry, coverage or delivery observations | No | Yes |
| Read, reply, edit, discard or confirm an AI draft | Its author only | Its author only |
| Grant, change or revoke cook assignments through the API | Undefined; no endpoint | Undefined; no endpoint |

Manual delivery confirmation has always allowed both roles; AI pantry-language
handling has always been cook-only. This difference is preserved. Existing
validation, completed-meal restrictions, spending limits, party reviews and
idempotency still apply in addition to authorization. Purchase recording checks
the current grocery purchaser setting under the household transaction lock;
changing that setting removes the former purchaser's recording permission. No AI request places an
external order.

The assignment-management row is genuinely undefined. Adding a household-facing
grant/revoke endpoint would create a new permission and needs an explicit
product decision. This change does not introduce it. Unknown permission names
and roles are denied by default.

## Identity, active assignments and records

- The server resolves `kitchen_session` against the hashed, revocable login
  session table. Browser-supplied household IDs, member names, roles, or stored
  selections never establish permission.
- `core/permissions.py` defines the action-to-role table. HTTP handlers and
  shared manual/AI services use `core/auth.py` to query the current membership
  from PostgreSQL, even if the SQLAlchemy session already cached an old row.
- In the existing schema, the presence of a membership row means active access.
  Ending an assignment means deleting that `(household_id, user_id)` row through
  existing trusted database maintenance. The next request is denied even when
  the user's sign-in cookie remains valid. Other assignments remain usable.
  No status column, duplicate assignment table, or schema migration is needed.
- Writers use the existing household-first transaction lock order, then a
  shared membership lock and a fresh permission check. Concurrent removal of
  that membership and a kitchen write are serialized until the write commits
  or rolls back. Read access is checked on each request.
- Nested diner, rule, meal, purchase, order, receipt, and draft references are
  resolved within the authorized household. AI drafts also require their
  author's user ID. Parent-owned party reviews and recipe selections are
  reached through an authorized meal. Base recipes are an intentionally shared
  catalog, not another household's private records.
- LangGraph context is built only after checking the selected household.
  Roster, calendar, pantry and incoming orders come from that household. Each
  model step rechecks membership. The server checks again after a model call,
  before saving a preview, and on confirmation. A clarification cannot bypass
  the post-model check. A model's proposed IDs and names never grant access.

## Active household and open pages

The dashboard always displays **Active household**, including for a cook with
one assignment. A cook assigned to several households must choose one on first
entry. The per-tab, per-user remembered choice is accepted only if it remains
in the server's current membership list. A revoked or explicitly cleared choice
never silently switches the cook to another household.

Changing household resets meal selection, pantry focus, grocery windows, and
mounted feature forms. Changing role also remounts the current view. The browser
rechecks `/api/auth/me` on focus, when returning to a visible tab, and every
15 seconds while visible. A missing-membership response from any household
request clears the affected view immediately and refreshes assignments. Stale
responses cannot restore an older assignment list. Ordinary missing-record
errors do not clear a valid household.

Server checks apply on every request regardless of browser refresh timing.
Revocation does not invalidate the cook's other assignments or entire login
session. Data already delivered to a browser cannot be recalled, but the open
view is cleared on revalidation and subsequent access is denied by the API.

## Regression coverage

`backend/tests/test_authorization.py` uses an isolated PostgreSQL schema, two
households, a cook assigned to both, and a second cook assigned only to the
first. Fake models record the actual LangGraph context without paid calls.

Coverage includes all household endpoint methods, role restrictions, foreign
IDs under an otherwise authorized URL, private AI drafts, household-specific
model context, assignment removal with the original cookie still in use,
revocation during a model response, cached membership changes, and preservation
of the established delivery permissions. The route coverage check fails if a
household endpoint is added without an authorization case.

Frontend tests cover explicit selection, per-user persistence, rejection of a
revoked remembered household, focus/visibility/polling refresh, stale responses,
expired/replaced identities, and distinguishing a revoked assignment from a
missing record. From `frontend/`, run `npm.cmd test` and `npm.cmd run build`.

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q --tb=short
..\.venv\Scripts\python.exe -m alembic check
```


## Simplified MVP screens

The household now explicitly confirms menus through `POST /meals/{date}/{slot}/selection`.
This is a product change from the earlier request-only UI. It uses `menus.confirm`,
while the legacy `PUT /menu` endpoint remains cook-only. Weekly planning uses
`menus.plan` for both roles. Draft ownership remains per user, and confirmation
rechecks current access and the saved record revision.

The household's four tabs are Home, Calendar, My Cook and Settings. The cook's five tabs
are Home, Upcoming, Groceries, Requests and Settings. Groceries exposes priced
requests and receipts; the household reviews and confirms its assigned purchases
in My Cook. Full pantry inventory is not a navigation screen.
Hiding a screen does not confer or revoke API permission.

`POST /meals/{date}/{slot}/prepared` is cook-only. It uses a stable action key
and expected meal revision, derives estimated usage on the server, and reuses
the completion transaction. Missing stock stays unknown. Recorded stock that
cannot cover the estimate becomes unknown; no balance can become negative.
The original strict completion endpoint retains its measured-stock requirement.
