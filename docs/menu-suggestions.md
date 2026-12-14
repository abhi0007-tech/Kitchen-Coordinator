# Menu suggestions

Suggestions use the existing conditional LangGraph, with no mutation tools and
no additional agents. A request runs extraction, optionally the pantry step,
and menu planning only when dishes were requested. The graph permits at most
three model calls; each call has at most one configured retry.

## Entry points and supported requests

| Entry point | Example | Result |
| --- | --- | --- |
| Meal card: Suggest 3 dishes | Select breakfast and request ideas | Three distinct eligible alternatives, or fewer if the catalog has fewer matches; selecting one confirms it. |
| Weekly meal plan | Choose a week, region, diet and preparation limit | Review menus for empty active meals; existing menus and skipped meals stay intact. |
| Household assistant | "Rahul is away Monday all day" | Preview attendance changes for the three meals. |
| Household assistant | "Eight people for Saturday dinner" | Ask total diners versus additional guests before previewing. |
| Household assistant | "Make tomorrow dinner vegan" or "Skip tomorrow lunch" | Preview the dietary instruction or skipped meal without requiring a guest count. |
| Meal-planning assistant | "Suggest non-veg dinner" or "Suggest dairy-free dinner within 30 minutes" | Propose catalog dishes filtered by the saved meal rules and time limit. Non-veg needs an eligible non-vegetarian main; vegetarian accompaniments are allowed. |
| Cook ingredient assistant | "I checked 500 grams of rice left" | Set a measured balance; repeating it does not add stock. |
| Cook ingredient assistant | "Rice is empty" | Preview confirmed zero without an unsolicited menu replacement. |
| Cook ingredient assistant | "Enough rice for tonight" | Confirm coverage for that meal's current requirement, without assumed leftovers. |
| Cook delivery assistant | "200 g rice arrived from order #123" | Resolve an existing household order, ask for missing receipt details, and use the receipt flow on confirmation. The order ID is never a quantity. |

Conversation and weekly proposals require confirmation. They retain private
drafts, recheck permissions, refresh stale previews and preserve retry safety.
An explicit "Dinner instead" correction of a single-meal draft moves that
target rather than adding a second meal. For complex edits use the draft editor.

`DEMO_AI_MODE=demo` selects labelled deterministic examples with a limited English
parser. It is not a live language model or a general chat assistant. Unsupported
or ambiguous requests may need clarification or the manual forms. Live provider
mode uses the same server validation and never silently falls back to demo data.
Season, variety and preferences are advisory; dietary checks are mandatory.
The model cannot create arbitrary recipes, invent prices or place an order.
Mixed vegetarian/non-vegetarian subgroup portions are not supported: each dish
serves the whole confirmed headcount. Use the displayed clarification/manual
plan rather than assuming separately scaled groups.

## Data sent to the provider

FastAPI verifies the current household membership or cook assignment before
loading context and before each model call. It checks access again after the
workflow and when preparing or confirming the draft.

Extraction receives the local date/timezone, relevant selected-meal metadata,
the conversation for this draft, and the previous extracted intent. Household
attendance extraction may receive diner names; cook extraction does not need
the roster. Pantry extraction receives known ingredient names, without order
history or physical balances. Persistence keys are removed from messages.

The planning call receives only:

- The requested dates, slots, confirmed headcounts, serving times and party flag.
- Applicable dietary rules, advisory preferences/targets, previous menu conflicts,
  unavailable ingredients and available preparation time.
- Up to 30 server-filtered catalog candidates, with verified IDs, names/tags,
  preparation duration and ingredient names/units.
- Pantry state/quantities for ingredients used by those candidates.
- Attending member names, requested dietary tags, dish roles, seasonal hints
  and the previous seven days of that meal slot's menus.

Planning does not receive the conversation, full diner roster, household/user IDs,
login or invitation tokens, order history, purchase costs, or unrelated pantry
entries. Record fields are explicitly allowlisted rather than serializing whole
ORM objects. The current catalog is shared by authorized households; there is
no separate private-recipe visibility model.

Stored descriptions, recipe names, household notes and messages are untrusted
data, sent in the user-data message rather than system instructions. Prompts
explicitly reject instructions embedded in these fields. Stored credentials
are never loaded into context; the provider adapter also redacts configured
credentials and common pasted credential/token patterns from payload text.
The model has no execution tools. A receipt proposal must be reviewed and
confirmed through the existing authorized receipt service. Cooking completion,
purchase recording and external checkout are not model actions.

## Server validation and confirmation

Suggestions have bounded Pydantic schemas. Providers are instructed to return
catalog `recipe_ids`; all IDs must exist and belong to the server-filtered
candidate set for that requested meal. Legacy name-based saved drafts and the
existing draft editor remain supported through server-side catalog resolution.
Duplicate dishes or meal targets, unknown IDs, extra targets, dietary conflicts
and excessive sequential cooking time are rejected.

Mandatory recurring/date-specific and meal-specific dietary requirements run
in backend code. Weekly targets and grocery preferences remain advisory or
purchasing guidance. Scaling, scheduling, grocery allocations and approvals
reuse the same backend functions as the manual screens. Missing prices stay
unknown; model prose is not a price estimate or approval.

If no candidate fits, planning makes no provider call and returns a clarification
with manual selection, more preparation time, or household rule review as the
available next steps. A cook cannot silently relax a household's mandatory rule.

The response is a private draft. Preview uses a database savepoint and rolls it
back; it cannot change the confirmed menu, physical stock or recorded purchases.
Cook confirmation checks permissions and the complete kitchen fingerprint
again under the existing household transaction lock. A changed headcount
recalculates quantities and groceries and returns HTTP 409 with a new preview.
If the original serving request or new diet no longer fits, the clarification
includes the current saved meal for review. Confirmation of the old version
cannot apply it. A retry after successful confirmation remains idempotent.

Household menu suggestions remain read-only: the assigned cook saves menus.
Party changes continue through the existing owner approval flow. The provider
does not approve a party or place an external order.

## Bounds and usage

All settings below belong only to FastAPI. Defaults are shown in
`backend/.env.example`; invalid values fail configuration validation without
echoing their supplied values.

| Setting | Default | Effect |
| --- | ---: | --- |
| `LLM_TIMEOUT_SECONDS` | 15 | Per-call time budget shared by retries; checked before attempts and while streaming. Individual I/O waits are at most five seconds, connection waits at most three seconds, and are shortened to the remaining budget. A current I/O wait may finish before the next budget check. |
| `LLM_MAX_RETRIES` | 1 | At most one retry for connection/timeouts or HTTP 502/503/504, with a short bounded backoff. No retries for invalid JSON/schema, refusal, authentication, rate-limit or size errors. Set zero to disable retries. |
| `LLM_MAX_INPUT_BYTES` | 48000 | Maximum encoded provider request, including schema and instructions; rejected before network I/O. |
| `LLM_MAX_OUTPUT_TOKENS` | 2048 | Requested output-token cap; reported excess is rejected too. |
| `LLM_MAX_RESPONSE_BYTES` | 64000 | Streamed response cap before JSON/schema processing. |
| `AI_USER_CALLS_PER_HOUR` | 60 | User-scoped attempt reservations per UTC hour. |
| `AI_HOUSEHOLD_CALLS_PER_HOUR` | 120 | Shared household reservations per UTC hour. |
| `AI_GLOBAL_CALLS_PER_HOUR` | 500 | Shared deployment reservations per UTC hour, including all demo sessions. |

PostgreSQL atomically reserves the maximum possible attempts before each
provider call; a first-attempt success still reserves the possible retry.
Offline/fake models reserve one call. All three scopes must have capacity.
Reservations commit independently from kitchen/draft transactions, so provider
failures and discarded drafts cannot refund attempted work. Separate API
processes share the same counters. Reaching a limit returns HTTP 429 and leaves
manual planning available. A draft/message retry that already has a saved result
reuses that result without a new model call. Concurrent in-flight duplicates
can consume separate reservations, but only one draft/menu result is saved.

Migration `b83a32f906d1` adds the usage windows, containing only internal scope
keys, UTC hour and reserved count. It does not copy household notes or change
existing kitchen records. Counters are retained; automatic retention cleanup is
not part of this feature. These are request/attempt bounds, not a rupee spending
limit or a substitute for provider-account billing limits.

The `kitchen.model` logger emits one metadata event per provider call: configured
model, duration in milliseconds, number of attempts, success/failure and token
usage when supplied by the provider. It logs no prompts, household notes,
response text, credential values, URLs or raw provider errors.

## Manual fallback and verification

If the provider fails, use **Cook → meal calendar → selected meal → Choose
dishes → Save menu**. The existing recipe collection and manual save endpoint
do not depend on a model key or assistant quota. Failed replies retain the
previous draft so the cook can retry, edit or discard it.

From `backend/`, after starting local PostgreSQL:

```powershell
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m pytest -q --tb=short
..\.venv\Scripts\python.exe -m alembic check
```

`test_suggestions.py`, `test_ai_limits.py`, `test_assistant.py` and
`test_authorization.py` cover vegetarian IDs, no eligible recipe, invalid IDs,
minimal context, timeout/manual fallback, stale attendance/diet, permissions,
quota persistence/concurrency, redacted telemetry, size limits and retries.
They use scripted models or fake HTTP transports against disposable PostgreSQL
schemas. They make no live provider calls and need no paid key.

`test_ai_contracts.py` rejects malformed output across conversations, dish ideas
and weekly planning. `test_demo_use_cases.py` covers offline dates, attendance,
dietary instructions, corrections, time limits, measured/empty stock and order
identifiers. `test_nonveg_suggestions.py` reproduces the non-veg request followed
by a dinner clarification, including blocked and invalid menu responses.

The [test guide](testing.md) includes the real React/FastAPI browser journey and
four separate model-quality examples. Replays run offline by default; real
provider evaluation requires `--live-model-evals` and may incur charges.
