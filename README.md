# Kitchen Coordinator

**Live demo: pending Render publication.**
Target: Render Free (React/FastAPI) + Neon Free (PostgreSQL).
[Render deployment instructions](docs/render-deployment.md).
[Deploy this repository to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator).
Verified local app: [http://127.0.0.1:5173](http://127.0.0.1:5173).
[80-second walkthrough: shot list and narration](docs/reviewer-walkthrough.md)
— recording pending.

A mobile-friendly household meal planner and cook dashboard built with React
(JavaScript/JSX), FastAPI, PostgreSQL and LangGraph. Plan diners and parties,
choose recipes, scale ingredients, schedule cooking, check pantry stock, and
share one grocery calculation. Owner approval, external purchase records,
partial deliveries and meal completion keep spending and stock accountable.

## Try the Saturday scenario

1. Open the app and click **Try demo** below the sign-in form. No password is needed. Each new browser
   session gets its own Anita/Rahul/Meera/Arjun household and assigned cook Priya.
   The cook is not a diner. Use **Household / Cook** in the banner to switch roles.
   Refresh keeps the selected role and saved data. Access lasts seven days.
2. Click **Saturday dinner → Use Saturday example → Preview request**. The
   message adds eight guests to all four household members for a vegetarian
   dinner at 7 PM with a ₹3,000 budget. Check **existing 4 → proposed 12** and
   the explicit date. The calendar changes only when you **Confirm displayed changes**.
3. Switch to **Cook → Saturday dinner**. Select **Dal tadka**, then **Jeera
   rice**, and **Save menu**. Both dishes serve 12: **600 g dry dal**, **900 g
   uncooked rice**, **6 g cumin**. Estimated starts: **5:55 PM**, **6:35 PM**.
4. **Check ingredients → Open grocery list** uses the Friday–Saturday window.
   Friday dinner for two already needs **150 g rice**. Confirmed stock is
   **500 g**; an outstanding **300 g** order is due Saturday at **5 PM**, before
   rice preparation. Rice to buy is **250 g** (150 + 900 − 500 − 300).
5. Switch to **Household → Saturday dinner**. Set **Guests in addition to
   household members** to **6**, then **Save meal**. Switch to Cook: **10 diners**,
   the same menu, **750 g rice**, and **100 g rice to buy**. Refresh and check
   the household view too. Don't record receipts before this comparison.

Friday and Saturday buttons show the scenario's actual dates. The dates are
chosen when the session starts and stay fixed. Demo requests interpret relative
weekdays from that scenario's Thursday; normal household requests and the
calendar's **Use household today** keep real local-date behavior (Asia/Kolkata).
**Try a clarification** asks whether “Eight people” means total or extra; answer
**eight total**, review 8, then discard if you want to keep the current plan.
Two tabs share one demo. For isolation, use genuinely separate browser profiles
or a normal and private session; foreign household requests return 404.

## What the assistant does

Demo-specific components and styles live in `frontend/src/demo/`. Isolated
session routes, seed data, offline responses, and the reviewer smoke script live
in `backend/app/demo/`. Main application files contain only integration hooks;
the demo reuses the normal meal, pantry, grocery, and permission functions.

One LangGraph workflow routes to Household Request, Meal Planning, or Pantry &
Grocery steps. Pydantic structures the proposals. The model extracts requests,
proposes existing recipe names, and interprets observations. Drafts are private
to a signed-in identity and household. You can clarify, edit, confirm or discard.
Stale previews require review again; duplicate confirmations apply once.

**Try demo uses explicitly labelled deterministic offline responses**, limited
to the documented examples. It is not a live LLM demonstration. A configurable
server-side LLM adapter is also implemented; keys never enter the frontend.
Set `DEMO_AI_MODE=provider` plus `LLM_API_KEY` to use it for demo identities;
ordinary accounts use `AI_MODEL_MODE=provider`. See `.env.example`.

FastAPI resolves permissions and IDs, enforces mandatory dietary rules, and
calculates portions, decimal recipe quantities, sequential cooking times,
pantry/order allocation, spending limits and approval state. Pantry checks
replace the measured balance. “Enough for tonight” is meal-specific coverage,
not assumed stock for later meals. Missing prices stay unknown.

Purchases are placed **outside** this app. The cook records the actual external
purchase and line costs after any required owner approval. An incoming order is
not physical stock: only a confirmed receipt adds the quantity actually
received. Meal completion deducts reviewed actual usage once. The walkthrough
includes a separate party-approval / 200 g partial-receipt / Friday-completion
path. No assistant message places an external order.

## Run locally (Windows PowerShell)

See [Configuration and secrets](docs/configuration.md) for backend-only provider
keys, environment precedence, public frontend settings, production secret
injection, and checks that use dummy credentials. Existing run commands below
remain valid.

Requires Docker Desktop's Linux engine, Python 3.10+ and Node 20.19+ or 22.12+.
From the repository root:

```powershell
cd 'D:\Home Cook Plan'
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv  # First setup only
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
docker compose up -d --wait db
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

In a second terminal:

```powershell
cd 'D:\Home Cook Plan\frontend'
npm.cmd ci
npm.cmd run dev
```

Open **http://127.0.0.1:5173**. Vite proxies relative `/api` to port 8001.
Direct health: **http://127.0.0.1:8001/api/health**; API docs: `/docs` on 8001.
Health through Vite: **http://127.0.0.1:5173/api/health**.
The root `.env` is ignored. Its local defaults consistently use database
`kitchen_coordinator`, user `kitchen`, password `kitchen_local`, host
`127.0.0.1`, PostgreSQL port `5432`. FastAPI runs on the host, not inside Compose.
The named PostgreSQL volume persists; do not remove it when stopping services.

**Try demo seeds itself**; no shared account seed is needed. For optional local
legacy accounts, run `python -m app.seed` from `backend/` with the virtualenv.
Accounts `household@kitchen.demo`, `cook@kitchen.demo`, `other@kitchen.demo` use
`KitchenDemo!2026`. Do not create these shared accounts in a public deployment.
Existing work and saved local plans are preserved.

## Checks actually run

- **120 backend tests passed** against PostgreSQL. Tests migrate a unique schema
  up/down/up and roll back their data, preserving the development household.
  Nine new demo tests cover the full 12→10 journey, isolation, role restrictions,
  refresh/resume, clarification, discard, stale preview, simulated model failure,
  party approval, and duplicate receipt/completion handling.
- **Frontend production build passed**. Built assets contain no localhost API
  references. **Alembic check passed** with no schema drift.
- **HTTP reviewer smoke passed** directly (8001), through Vite (5173), and through
  the built deployment container (8002). The container also migrated a fresh
  disposable PostgreSQL database and served the frontend and API together.
- **Neon cloud database verified** at migration head `46c0f55abcde` (22 tables).
  The local app connected to Neon over TLS and passed the full HTTP reviewer
  journey on scenario dates **2026-12-11 / 2026-12-12**: preview/confirm/retry,
  600 g dal / 900 g rice, rice purchase 250 g → 100 g, refresh, both roles and
  independent-session isolation. An initial database error was followed by a
  successful full rerun with a longer diagnostic HTTP timeout. This verifies
  Neon-backed behavior; the public Render service remains unpublished.
- **Docker image built**. Five Rancher resources rendered with the intended
  image, namespace, Secret reference and persistent volume. They have **not**
  been applied to a Rancher cluster.
- Demo and workflow tests use deterministic/stubbed models. **Live provider
  smoke skipped: no provider key configured.** Simulated provider failure leaves
  saved kitchen data unchanged and manual editing usable.
- **Hosted smoke, phone-width visual QA and recording pending.** No physical
  device or browser emulation was used. The browser host was unavailable; review
  also denied access to the existing Chrome window containing unrelated content.

Re-run from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m alembic check
..\.venv\Scripts\python.exe -m app.reviewer_smoke --url http://127.0.0.1:5173
..\.venv\Scripts\python.exe -m app.assistant_smoke
```

The HTTP smoke creates only its own new demo sessions; it does not reset other
kitchens. From `frontend/`: `npm.cmd run build`.

## Deployment and reviewer materials

[Render + Neon guide](docs/render-deployment.md) covers the selected free hosting
setup. The root `render.yaml` configures one free Docker service; supply the
database URL privately. Publication requires the project GitHub repository and
authenticated Render access. A public URL has not yet been verified.

The earlier [Rancher deployment guide](docs/deployment.md) has the container build/push, secret
setup, manifest rendering, rollout and hosted smoke commands. The app is ready
for one HTTPS origin; migrations run before serving. A dedicated PostgreSQL
StatefulSet uses persistent storage. Server-side secrets are injected at runtime.
Only `docker-desktop` access is configured here. Rancher context/namespace,
registry, hostname and ingress/TLS settings are still needed before deployment.

- [Walkthrough script and pending recording](docs/reviewer-walkthrough.md)
- [Rancher manifests and deploy script](deploy/rancher/)
- [Preserved Phase 1–6 implementation notes](docs/phases-1-6.md)

Pantry deductions, receipts and approvals are implemented. External checkout,
registration/invitations, automatic purchases and automatic demo-data cleanup
are outside this deliverable.
