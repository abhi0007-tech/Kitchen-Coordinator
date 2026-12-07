# Render Free + Neon Free

[Configuration and server-side secrets](configuration.md) lists the supported
variables and how to enable the live provider without exposing a key to React.

The root `render.yaml` defines one **Free Docker web service**, in Ohio to match
the supplied Neon's AWS US East (Ohio) region. React and FastAPI share its HTTPS
origin. PostgreSQL stays on Neon; the Blueprint creates no Render database or
paid resource. The existing container runs migrations before starting Uvicorn.

The cloud connection is stored locally in ignored `.local/neon.env`; the local
Docker database settings in the root `.env` are preserved. The URL uses the
`postgresql+psycopg://` scheme, with the supplied TLS parameters retained. Never
commit a real connection string to this file, `render.yaml`, or frontend code.

Verified: TLS database access, migration head `46c0f55abcde`, 22 application
tables, and the complete reviewer HTTP smoke using a local app connected to
Neon. The smoke confirmed both role views, the 12-to-10 diner edit, rice purchase
250 g to 100 g, refresh, and cross-session isolation. Model mode was the labelled
offline demo. The hosted Render URL still requires creation and verification.

## Publish

The source is published at
[abhi0007-tech/Kitchen-Coordinator](https://github.com/abhi0007-tech/Kitchen-Coordinator).
Use [Deploy to Render](https://render.com/deploy?repo=https://github.com/abhi0007-tech/Kitchen-Coordinator)
to open this repository's Blueprint directly. Confirm Free and supply the private
database URL. Automatic deploys are off; deploy later code updates explicitly.

1. Create an empty private GitHub repository for Kitchen Coordinator. Give the
   connected GitHub app and Render access to that specific repository.
2. Push this project's source, root Dockerfile, `.dockerignore`, and
   `render.yaml`. Exclude `.env`, `.local`, `.venv`, caches, and `node_modules`.
3. In the Render Dashboard, choose **New → Blueprint**, connect that repository,
   and select the branch containing this version.
4. Confirm the service's plan is **Free**. Enter the `DATABASE_URL` from the
   private local cloud configuration when prompted. Leave the other Blueprint
   settings as supplied; they enable the labelled offline demo without an LLM key.
5. Deploy. Wait for **Live**, then verify `https://YOUR-SERVICE.onrender.com/api/health`
   returns `{"status":"ok","database":"connected"}`.
6. Open the HTTPS root in a fresh session and click **Try demo**. Follow the
   README's Saturday example. Run the HTTP smoke against that same public URL:

   ```powershell
   cd 'D:\Home Cook Plan\backend'
   ..\.venv\Scripts\python.exe -m app.reviewer_smoke --url https://YOUR-SERVICE.onrender.com
   ```

For an existing Render service, select Docker, repository root as the build
context, `./Dockerfile`, and `/api/health` as the health path. Leave Docker Command
blank so the image's migration/start command runs. Copy the non-secret settings
from `render.yaml`; add `DATABASE_URL` privately in Environment settings.

Automated deployment can use a Render API key stored only in the ignored
`.local/render.env` file as `RENDER_API_KEY=...`. Do not paste API keys into chat.
A target GitHub repository URL and authenticated Render access are required
before publication can proceed. No credentials are included in the Blueprint.

Both services have free usage limits. Render's Free web service sleeps after
15 minutes without inbound traffic and may take about a minute to wake up.
Neon's Free compute also sleeps when idle. The first health request can require
a retry after a cold start. This setup is intended for the reviewer demo.
See [Render Free limits](https://render.com/docs/free),
[Blueprint configuration](https://render.com/docs/blueprint-spec), and
[Neon plans](https://neon.com/pricing).
