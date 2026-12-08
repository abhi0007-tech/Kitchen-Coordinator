# Repeatable deployment and recovery

The configured public target is the Docker web service in `render.yaml`, with
PostgreSQL supplied by Neon. The existing Rancher manifests remain available.
Both serve React and FastAPI from one origin. LangGraph runs during API requests
and persists drafts in PostgreSQL. No implemented workflow requires a durable
background worker, so no worker or queue is configured.

## Production contract

| Setting | Required value or behavior |
| --- | --- |
| Frontend API | Build-time `VITE_API_BASE_URL=/api`; public settings only |
| Origins | Frontend and API share the same HTTPS origin; no cross-origin CORS permissions are enabled |
| Authentication | `COOKIE_SECURE=true` behind HTTPS; server-verified database sessions with HttpOnly, SameSite=Strict, `/api` cookies lasting seven days |
| Startup | `python -m app.serve` from `backend/` (`/app/backend` in the image); one Uvicorn process on `0.0.0.0:$PORT`, without reload |
| Port | Render sets `PORT=10000`; Rancher service targets `PORT=8001` |
| Database | Private `DATABASE_URL`; PostgreSQL with psycopg. Render/Neon retains the provider's TLS/channel-binding parameters. Rancher uses internal host `postgres:5432` |
| Readiness | `GET /api/ready`: `SELECT 1`, HTTP 200 when connected or redacted HTTP 503 when unavailable; no LLM or household data access |
| Existing health URL | `/api/health` retains its response and behavior |
| Liveness | Rancher checks `/`, independent of database availability; startup/readiness and Docker health use `/api/ready` |
| Assistant | `DEMO_AI_MODE=demo` keeps the labelled example offline. Provider credentials stay in platform secrets; `LLM_REQUIRED=false` preserves manual entry without a key |

Readiness checks connectivity, not compatibility with an older image. Startup
migrations and release checks establish schema state. The current SQLAlchemy
defaults permit up to 15 pooled/overflow connections per process; account for
the database connection budget before scaling beyond the configured single
web replica. A migration job also needs a database connection.

## PR checks and locked inputs

`.github/workflows/ci.yaml` runs on pull requests and pushes to `main` or the
review branch. It uses read-only repository permission and no cloud/provider
secrets. It installs with `npm ci` and pip hash verification, builds React, runs
migrations and the complete offline API/browser suite against disposable
PostgreSQL, then builds and smoke-tests the production image. Paid model
evaluations stay skipped. Git credentials are not persisted by checkout, and
there is no deployment or registry-push step.

The Python locks target **Python 3.12 on Linux**, matching Docker and CI.
`requirements.txt` / `requirements-dev.txt` remain the human-edited inputs and
support the existing Windows development setup. Runtime and development locks
share runtime pins; `deploy/check_locks.py` rejects incompatible inputs.
Container bases, PostgreSQL and GitHub actions are pinned by digest/commit.

After changing dependency inputs, regenerate from the repository root:

```powershell
docker build -f deploy/locks.Dockerfile --output type=local,dest=.local/locks .
Copy-Item .local/locks/requirements.lock backend/requirements.lock
Copy-Item .local/locks/requirements-dev.lock backend/requirements-dev.lock
.\.venv\Scripts\python.exe deploy/check_locks.py
```

The compiler preserves existing versions unless an input requires a change.
For an intentional upgrade, update the input to the chosen version, regenerate,
review both locks, and run the checks. Review base-image updates separately.
Keep the Python digest consistent between the two Dockerfiles, and PostgreSQL's
digest consistent across Compose, CI, Rancher and `deploy/smoke.py`. Tag releases
by commit and retain each immutable image digest, including the previous release.
The Rancher renderer accepts image digests.

## Local production verification

From the repository root, with local Docker running and Python development
dependencies installed:

```powershell
docker build --build-arg VITE_API_BASE_URL=/api -t kitchen-coordinator:verify .
.\.venv\Scripts\python.exe deploy/smoke.py --image kitchen-coordinator:verify --port 10000
```

Use `--port 8001` for the Rancher container port. The smoke refuses remote Docker
contexts, creates UUID-named containers/network/volume with synthetic credentials,
and removes only its own resources. It never reads the Neon secret file or mounts
the existing local database volume. It verifies:

- Built React has no localhost URL and serves alongside the API.
- Offline demo preview/confirmation, both roles, refresh, isolation, and rice
  purchases changing from 250 g to 100 g.
- Database outage returns readiness 503 while the frontend remains available;
  PostgreSQL restart preserves saved records and restores readiness.
- A custom-format backup restores calendar, pantry, orders, drafts and migration
  state into a different empty database.
- An already migrated database starts with migrations disabled.

These checks passed locally, along with the complete offline Linux suite and
browser-emulated phone checks. An arbitrary historical image's compatibility
with a newer schema still needs a separate rollback test.

## Migration timing and replica safety

By default, `MIGRATE_ON_STARTUP=true`. Before Uvicorn listens, `app.serve` calls
the same migrator as `python -m app.migrate`. It acquires PostgreSQL transaction
advisory lock **739418207**, runs Alembic to `head` on that connection, and commits
before releasing the lock. Concurrent replicas wait, then recheck the revision;
they cannot apply DDL simultaneously. Waiting replicas can time out and be
retried by the host. Use this wrapper for release migrations too: independent
bare Alembic commands do not participate in this lock.

Migrations use `MIGRATION_LOCK_TIMEOUT_SECONDS=60` and
`MIGRATION_STATEMENT_TIMEOUT_SECONDS=300`. `SET LOCAL` keeps these values out of
the normal API pool, whose query timeout stays three seconds. The migration
statement timeout applies per statement, not to the whole release. For long
migrations, arrange a controlled migration phase and adequate hosting startup
windows; Rancher's current startup probe allows about five minutes.

The Render Blueprint uses startup migrations. If a separate release phase is
configured later, supply its DDL-capable database connection, run
`python -m app.migrate` once, wait for success, then start web replicas with
`MIGRATE_ON_STARTUP=false`. The migration process needs database access, not an
LLM key. A fresh database needs migrations before startup is disabled. API-only
development using Uvicorn directly also requires a prior migration step.

For rolling releases, prefer additive migrations compatible with both versions.
Introduce fields before depending on them, and remove old fields only after old
replicas are gone. `alembic check` detects ORM/schema drift; compatibility still
requires testing the intended application and database schema together.

## PostgreSQL backup and restore

Back up before migrations and retain the image digest plus Alembic revision
with the archive. A volume/PVC provides persistence, not a backup. Configure an
operator-owned retention schedule and encrypted, access-restricted storage;
archives contain private household data and sessions. Check the actual Neon
plan's recovery features and retention rather than assuming they are enabled.

With the local Compose defaults (user `kitchen`, database `kitchen_coordinator`),
run from the repository root:

```powershell
New-Item -ItemType Directory -Force .local/backups | Out-Null
docker compose exec -T db pg_dump -U kitchen -d kitchen_coordinator --format=custom --file=/tmp/kitchen.dump
docker compose cp db:/tmp/kitchen.dump .local/backups/kitchen-before-release.dump
```

Copying the binary archive avoids Windows PowerShell text redirection. Replace
the non-secret user/database names if changed locally. Restore first into a
**new, empty database**, preserving the original:

```powershell
docker compose exec -T db createdb -U kitchen kitchen_restore_check
docker compose cp .local/backups/kitchen-before-release.dump db:/tmp/kitchen-restore.dump
docker compose exec -T db pg_restore -U kitchen -d kitchen_restore_check --exit-on-error --single-transaction --no-owner --no-privileges /tmp/kitchen-restore.dump
docker compose exec -T db psql -U kitchen -d kitchen_restore_check -Atc "SELECT version_num FROM alembic_version;"
```

Compare expected record counts and run the intended application image against
the restored database before changing any live connection. The smoke exercises
these dump/restore flags against disposable PostgreSQL 17 data.

For Neon, install compatible PostgreSQL client tools. Define private libpq
service/password files outside Git and images, with `kitchen_prod` and a separate
`kitchen_restore` service specifying the host, port, database, user and TLS
settings. Store them in ignored `.local/pg_service.conf` and `.local/pgpass`,
restrict access to those files, then run from the repository root:

```powershell
$env:PGSERVICEFILE=(Resolve-Path .local/pg_service.conf).Path
$env:PGPASSFILE=(Resolve-Path .local/pgpass).Path
pg_dump --dbname="service=kitchen_prod" --format=custom --file=.local/backups/kitchen-before-release.dump
pg_restore --dbname="service=kitchen_restore" --exit-on-error --single-transaction --no-owner --no-privileges .local/backups/kitchen-before-release.dump
```

`kitchen_restore` must point to a separately provisioned empty database. These
libpq tools do not accept SQLAlchemy's `+psycopg` URL scheme. Restore commands
omit ownership and privileges; configure target roles/grants separately. See PostgreSQL's
[pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html),
[pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html), and
[service-file](https://www.postgresql.org/docs/17/libpq-pgservice.html) references.

## Application rollback after a migration

1. Stop further releases; record the current image digest and database revision.
   Preserve the post-migration database and purchase/receipt history.
2. Establish that the previous application supports the **current** schema. If
   compatible, select that immutable image and disable its startup migrations.
   This release supports `MIGRATE_ON_STARTUP=false`; verify support in any older
   image before relying on the flag.
3. For an older image lacking the flag, bypass its migration wrapper with an
   explicit command only after compatibility testing:
   `python -m uvicorn app.main:app --host 0.0.0.0 --port 10000` for Render, or port
   `8001` for Rancher. An older image may also need its existing `/api/health`
   probe instead of `/api/ready`.
4. Check readiness, authentication, the saved calendar and grocery journey.
   Restore the chosen normal migration strategy on the next forward release.
5. If incompatible, use a forward fix or a planned restore to a separate database
   from the pre-migration backup. Account for post-backup writes before switching
   traffic/connections. An image rollback does not reverse schema/data changes;
   do not automatically run `alembic downgrade` against live data.

For Render, choose the retained image/release and its command/environment in the
dashboard. For Rancher, render an overlay with the retained digest and chosen
startup settings before applying it. A bare rollout undo can restore an old
migration command too, so it is not a complete recovery procedure.

## Remaining hosting settings

- Render: select the release branch, root Docker context and `Dockerfile`; leave
  Docker Command blank normally. Keep automatic deploys off. Set private
  `DATABASE_URL`, HTTPS `COOKIE_SECURE=true`, `PORT=10000`, and `/api/ready`.
- Rancher: provide context, namespace, immutable registry image/pull access,
  ingress hostname/class, TLS secret and storage class. Retain database
  Secret/PVC credentials. No cluster apply was performed during this work.
- Optional live assistant: put `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` only in
  server-side platform settings. CI and the offline demo need no paid key.
- Enable Actions/required PR checks according to repository policy, and arrange
  backup retention plus a restore drill with the hosting owner.

Existing deployment links are retained. No live service, secret, database,
domain or cluster configuration was changed during local verification.
