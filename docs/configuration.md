# Configuration and secrets

The browser calls FastAPI's
`/api/households/{household_id}/assistant/drafts` endpoint. FastAPI checks the
session and household, runs LangGraph, and calls the configured provider from
`backend/app/integrations/llm.py` using `httpx`. Neither React nor a separate
worker calls the provider. There is no worker process in this project.

## Local development

Keep the existing root `.env` for Docker Compose and the local database. To
configure the optional assistant, run from the repository root:

```powershell
if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (-not (Test-Path frontend/.env)) { Copy-Item frontend/.env.example frontend/.env }
```

Edit **backend/.env** locally and set `LLM_API_KEY` to your development provider
key. `OPENAI_API_KEY` is a compatible fallback; a nonempty `LLM_API_KEY` wins.
Set `AI_MODEL_MODE=provider` for ordinary accounts. Set `DEMO_AI_MODE=provider`
only if you want Try demo to use the provider instead of its labelled offline
examples. The root database settings are inherited unless you explicitly set
`DATABASE_URL` in `backend/.env`. Its commented example contains placeholders;
replace all of them and URL-encode any password when overriding the URL.

Restart FastAPI after changing server settings. The documented command remains:

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

Settings are centralized in `backend/app/core/config.py`. Precedence is **process
environment > backend/.env > root .env**, independent of working directory.
Files load once without expanding `${...}` inside credentials. Existing
deployment variable names remain supported. PostgreSQL URLs using `postgres://`
or `postgresql://` are normalized to the installed psycopg driver too.

The API and migrations require a valid `DATABASE_URL` before creating their
shared engine. The API validates settings on startup. The optional assistant
reports unavailable without a key and keeps manual forms usable. Set
`LLM_REQUIRED=true` to require a provider key at API/container startup. Provider
calls also validate their credential before sending a request. Invalid settings
name the variable, without echoing its value. Container migration connection
failures produce a generic error rather than a database traceback.

Validate configuration with dummy values, without connecting or calling an LLM:

```powershell
cd backend
$env:DATABASE_URL='postgresql+psycopg://test:dummy-password@127.0.0.1:1/test'
$env:LLM_API_KEY='dummy-provider-key'
$env:LLM_REQUIRED='true'
..\.venv\Scripts\python.exe -m app.core.config
```

Use a separate terminal for this check so dummy variables do not override your
normal development environment. `python -m app.assistant_smoke` is a separate,
explicit **live** provider test when a key is configured; it is not part of the
unit test suite.

## Groq

Create one key in [Groq API Keys](https://console.groq.com/keys). All three
LangGraph steps share the server-side provider. Configure `backend/.env`
locally, or the deployment platform's private environment settings:

```dotenv
LLM_API_KEY=replace-with-your-groq-key
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
AI_MODEL_MODE=provider
DEMO_AI_MODE=provider
```

Use `DEMO_AI_MODE=demo` to keep the public demo on its offline model. Changing
local variables requires restarting FastAPI; production changes require a
redeploy. The key belongs only on the backend, with no `VITE_` prefix.

The submission default is Groq-hosted `openai/gpt-oss-120b`. Explicit deployment
values override code defaults; update any older `LLM_MODEL` setting before
redeploying. Retries honor `Retry-After` within the original 15-second budget,
with at most one retry. Longer rate limits return a safe retry message; no
automatic provider fallback changes the model or saved data.

The model supports the workflow's best-effort structured JSON schemas. The
client omits the unsupported `store` field specifically for Groq's endpoint;
other compatible providers retain `store=false`. See Groq's
[structured output guide](https://console.groq.com/docs/structured-outputs)
and [API reference](https://console.groq.com/docs/api-reference).

An explicit smoke test sends synthetic pantry text to the configured provider
without writing kitchen data. From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m app.assistant_smoke
```

This is a live provider call, separate from the fake-client automated tests.

## Which process receives each variable?

| Process | Variables | Visibility |
| --- | --- | --- |
| Browser / Vite build | `VITE_API_BASE_URL` (default `/api`) | Public; embedded at build time |
| FastAPI + migrations | `DATABASE_URL` | Secret; required PostgreSQL connection |
| FastAPI provider | `LLM_API_KEY`, fallback `OPENAI_API_KEY` | Secret; Authorization header only |
| FastAPI provider | `LLM_BASE_URL`, `LLM_MODEL`, `LLM_REQUIRED`, `AI_MODEL_MODE`, `DEMO_AI_MODE` | Server configuration |
| FastAPI provider | `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `LLM_MAX_INPUT_BYTES`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_MAX_RESPONSE_BYTES` | Server-only time and size limits |
| FastAPI | `AI_USER_CALLS_PER_HOUR`, `AI_HOUSEHOLD_CALLS_PER_HOUR`, `AI_GLOBAL_CALLS_PER_HOUR` | Server-only PostgreSQL-backed usage limits |
| FastAPI | `COOKIE_SECURE`, `DEMO_ENABLED`, `FRONTEND_DIST` | Server configuration |
| Container entry point | `PORT` (default `8001`) | Server configuration; explicit Uvicorn CLI flags still control development |
| Container/release migrations | `MIGRATE_ON_STARTUP`, `MIGRATION_LOCK_TIMEOUT_SECONDS`, `MIGRATION_STATEMENT_TIMEOUT_SECONDS` | Default startup migration; bounded transaction-local timeouts |
| Local PostgreSQL Compose service | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT` | Root `.env`; password is secret |
| Worker | None | No worker exists |

The frontend uses same-origin session cookies. Keep `VITE_API_BASE_URL=/api`
with the local Vite proxy and the deployed single-origin Docker service. An
absolute URL must resolve to the browser's own origin. Separate cross-origin
frontend/API authentication is not configured. Changing a `VITE_*` value needs
a new frontend build. Vite rejects unrecognized `VITE_*` variables; this project
only exposes the API base. Never prefix a provider key or database URL with
`VITE_`. Provider URLs must use HTTPS, except loopback HTTP for local providers,
and cannot contain credentials, query strings, or fragments.

The Docker frontend stage accepts only the public `VITE_API_BASE_URL` build
argument (default `/api`). Runtime server secrets are never build arguments.

`/api/ready` performs the database readiness check without an LLM call. See the
[deployment operations guide](deployment-operations.md) for exact startup,
locked builds, replica-safe migrations and recovery commands.

## Production secrets

For the existing Render service, set **Environment** values privately at runtime:
`DATABASE_URL`, `LLM_API_KEY` (or its existing alias), and optionally
`LLM_BASE_URL` / `LLM_MODEL`. Set `COOKIE_SECURE=true`; choose provider modes as
above, and `LLM_REQUIRED=true` if a live assistant is mandatory. Save and redeploy.
Do not add real values to `render.yaml`, Docker build arguments, the frontend
environment, or GitHub source. The Blueprint's offline demo still needs no LLM
key. The [Render guide](render-deployment.md) retains the deployment links.

For Rancher, use the existing namespace-scoped `kitchen-secrets` Kubernetes
Secret; `envFrom` injects it into the API container. Keep local secret files
under ignored `.local/`. See the [Rancher guide](deployment.md). No key belongs
in an image layer or a committed manifest.

Real `.env` / `.env.*` files at every depth, `.local/`, and logs are excluded by
Git and Docker rules. `.env.example` files remain available. Settings hide keys
and connection strings in their representation. SQL parameters stay hidden,
provider errors remain generic, and API startup disables HTTP client debug
logging that could include Authorization headers. Do not add logging of
settings dictionaries, prompts, provider responses, cookies, or request headers.

## Tests and credential rotation

Default backend tests clear provider keys, block real external provider HTTP,
and use injected structured models or fake HTTP clients. They need local
PostgreSQL and a built frontend/test browser for the browser journeys, not a
paid LLM key. See the [test setup and opt-in quality guide](testing.md).

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q --tb=short
```

If a credential is exposed, rotate it with its provider, then update the private
local environment and the deployment's secret settings. For a Neon database
password, update `.local/neon.env` and each deployed `DATABASE_URL`. Do not paste
replacement credentials into chat or commit them. Configuration checks do not
revoke credentials or rewrite Git history.

Provider bounds, shared attempt quotas, safe telemetry and the manual menu path
are documented in the [menu-suggestion guide](menu-suggestions.md). Apply
`alembic upgrade head` before starting a backend that uses the usage limiter.
