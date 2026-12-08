# Render Free + Neon Free

[Configuration and server-side secrets](configuration.md) lists the supported
variables and how to enable the live provider without exposing a key to React.

The root `render.yaml` defines one Docker web service with `plan: free`.
React and FastAPI share its HTTPS origin; PostgreSQL runs on Neon. The
container applies advisory-locked migrations before starting Uvicorn. Place the
app and database in nearby regions; the Blueprint defaults to Ohio.

Supply `DATABASE_URL` through Render's private Environment settings. Local
cloud connection settings can be stored in ignored `.local/neon.env`.
Use the `postgresql+psycopg://` scheme and preserve Neon's TLS parameters.
Keep real connection strings out of source files and frontend configuration.

## Publish

The source is published at
[abhi0007-tech/Kitchen-Coordinator](https://github.com/abhi0007-tech/Kitchen-Coordinator).
Use [Deploy to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator)
to open this repository's Blueprint directly. Confirm Free and supply the private
database URL. Automatic deploys are off; deploy later code updates explicitly.

1. Connect Render to this repository, or fork it into your own GitHub account
   and connect that fork.
2. Keep the root Dockerfile, `.dockerignore`, and `render.yaml` together.
   Exclude `.env`, `.local`, `.venv`, caches, and `node_modules`.
3. In the Render Dashboard, choose **New → Blueprint**, connect that repository,
   and select the branch containing this version.
4. Confirm the service's plan is **Free**. Enter the `DATABASE_URL` from the
   private local cloud configuration when prompted. Leave the other Blueprint
   settings as supplied; they enable the labelled offline demo without an LLM key.
5. Deploy. Wait for **Live**, then verify `https://YOUR-SERVICE.onrender.com/api/ready`
   returns `{"status":"ok","database":"connected"}`.
6. Open the HTTPS root in a fresh session and click **Try demo**. Follow the
   README's Saturday example. Run the HTTP smoke against that same public URL:

   ```powershell
   cd backend
   ..\.venv\Scripts\python.exe -m app.reviewer_smoke --url https://YOUR-SERVICE.onrender.com
   ```

For an existing Render service, select Docker, repository root as the build
context, `./Dockerfile`, and `/api/ready` as the health path. Leave Docker Command
blank so the image's migration/start command runs. Copy the non-secret settings
from `render.yaml`; add `DATABASE_URL` privately in Environment settings.

Automated deployment can use a Render API key stored only in the ignored
`.local/render.env` file as `RENDER_API_KEY=...`. Do not paste API keys into chat.
No credentials are included in the Blueprint.

`https://YOUR-SERVICE.onrender.com/api/health` remains supported. The image uses
hash-locked Python packages and a relative `/api` frontend URL. See the
[operations guide](deployment-operations.md) for verified PR/local checks,
migration timing and replica locks, backups, and rollback after a migration.
No live rollout was performed during this preparation.

Check the providers' current free-tier limits before deploying. Idle services
may need time to wake up; retry the health check after a cold start.
See [Render Free limits](https://render.com/docs/free),
[Blueprint configuration](https://render.com/docs/blueprint-spec), and
[Neon plans](https://neon.com/pricing).
