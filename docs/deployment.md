# Rancher deployment

Deploy the containerized frontend/API and PostgreSQL to a Kubernetes cluster
managed through Rancher. Configure the target context, namespace/project,
registry, hostname, ingress class, and TLS certificate for your environment.

The [Rancher kubectl guide](https://ranchermanager.docs.rancher.com/reference-guides/cli-with-rancher/kubectl-utility)
explains obtaining the target cluster's kubeconfig. Configure that locally; do
not commit it or paste its tokens into chat. The script always uses an explicit
context and does not change your default context.

## What is ready

- Root `Dockerfile`: builds React, installs Python dependencies, runs as a
  non-root user, serves the frontend and `/api` from one origin on port 8001.
- `python -m app.serve`: runs Alembic under a PostgreSQL advisory lock before
  starting Uvicorn. Application seeding runs only when a new demo starts.
- `deploy/rancher/`: one app replica, ClusterIP service, TLS ingress, PostgreSQL
  17 StatefulSet with a 2 GiB persistent volume. No public database port.
- Namespace-scoped `kitchen-secrets`: runtime database credentials and optional
  LLM key. The frontend uses relative `/api`; it needs no embedded API URL/key.
- `/api/ready` checks PostgreSQL without an LLM call. Liveness checks the frontend
  so a database outage does not repeatedly restart a healthy web process.

The cluster must have a default storage class, an ingress controller, DNS for
the public hostname, and a TLS secret for that hostname in the target namespace.
For a private image registry, configure its pull credentials/service account
in that namespace before rollout. Use a dedicated demo namespace/database.
PVCs persist through pod replacement; do not delete the namespace or PVC to
update the app. Arrange cluster/database backups with the cluster operator.

The [operations guide](deployment-operations.md) covers PR CI, locked images,
migration locking/timeouts, backup/restore and application rollback after a
migration. The renderer supports immutable image digests as well as tags.

## Exact deployment steps (PowerShell, repository root)

1. Configure the Rancher context and inspect it without printing credentials:

   ```powershell
   kubectl config get-contexts
   kubectl --context YOUR_RANCHER_CONTEXT cluster-info
   ```

2. Build and push to a registry your cluster can pull from. Replace the example
   image everywhere with the same real registry/tag. Authenticate to the registry
   using its existing local credential flow.

   ```powershell
   docker build -t YOUR_REGISTRY/kitchen-coordinator:phase7 .
   docker push YOUR_REGISTRY/kitchen-coordinator:phase7
   ```

3. Generate a fresh ignored runtime secret file. This prints no secret values.
   Run once per new deployment; retain the same credentials for an existing PVC.
   Optional provider keys can be added to this file server-side.

   ```powershell
   @'
   import secrets
   from pathlib import Path
   p = Path('.local/rancher.env')
   p.parent.mkdir(exist_ok=True)
   if p.exists():
       raise SystemExit('Existing secret file preserved. Reuse its database credentials.')
   password = secrets.token_hex(24)
   p.write_text('POSTGRES_USER=kitchen\nPOSTGRES_DB=kitchen_coordinator\n'
                + 'POSTGRES_PASSWORD=' + password + '\n'
                + 'DATABASE_URL=postgresql+psycopg://kitchen:' + password
                + '@postgres:5432/kitchen_coordinator\n', encoding='utf-8')
   '@ | .\.venv\Scripts\python.exe -
   ```

   `DATABASE_URL` must use the psycopg scheme shown. PostgreSQL credentials,
   database and service host match the StatefulSet. `COOKIE_SECURE=true` is
   enforced in the app deployment. `DEMO_AI_MODE=demo` uses explicitly labelled
   deterministic responses. To use a live provider, set that deployment variable
   to `provider`, and put `LLM_API_KEY`, `LLM_MODEL` and optionally `LLM_BASE_URL`
   in the secret file. Ordinary accounts use `AI_MODEL_MODE=provider`.

4. Render first, using actual cluster-specific values:

   ```powershell
   .\deploy\rancher\deploy.ps1 -Context YOUR_RANCHER_CONTEXT -Namespace kitchen-demo -Image YOUR_REGISTRY/kitchen-coordinator:phase7 -Hostname YOUR_PUBLIC_HOSTNAME -IngressClass YOUR_INGRESS_CLASS -TlsSecret kitchen-tls
   ```

   Inspect `.local/rancher-rendered/manifest.yaml`. It contains no credentials.
   Add `-RancherProject 'CLUSTER_ID:PROJECT_ID'` if the new namespace must be
   assigned to a Rancher project. The script creates a namespace, so the context
   needs permission to do that (or have an administrator provision it first).
   With the TLS/pull secrets ready, repeat the command with **`-Apply`**. This
   creates/updates the server-side secret, applies workloads, and waits for both
   rollouts. It never deletes persistent volumes. Existing database credentials
   must match the existing PVC; changing a Secret alone does not rotate them.

5. Verify DNS/TLS and the public app, not just the rollout:

   ```powershell
   Invoke-RestMethod https://YOUR_PUBLIC_HOSTNAME/api/health
   Invoke-RestMethod https://YOUR_PUBLIC_HOSTNAME/api/ready
   cd backend
   ..\.venv\Scripts\python.exe -m app.reviewer_smoke --url https://YOUR_PUBLIC_HOSTNAME
   ```

   The smoke creates only new isolated demo households. Then open the HTTPS URL
   in a fresh browser profile and follow the README. Verify phone-width calendar,
   preview/confirmation, role switching and groceries at 390 px, saved edits after
   refresh, and isolation using a separate profile. Add a public demo URL to
   the README after these checks succeed.

Do not run `python -m app.seed` in the public demo deployment: that optional local
command creates shared password demo accounts. New public demo sessions use
random inaccessible passwords and private cookie-bound owner/cook identities.
Access expires after seven days; data is retained in PostgreSQL. Automatic data
deletion/retention administration is not implemented. `DEMO_ENABLED=false`
disables new demo entry.

The secret setup follows Rancher's
[namespace Secret guidance](https://ranchermanager.docs.rancher.com/how-to-guides/new-user-guides/kubernetes-resources-setup/secrets).
