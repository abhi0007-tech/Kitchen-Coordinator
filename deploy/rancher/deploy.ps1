param(
    [Parameter(Mandatory=$true)][string]$Context,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9][a-z0-9-]*$')][string]$Namespace,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9./:_-]+(?::[A-Za-z0-9._-]+|@sha256:[a-f0-9]{64})$')][string]$Image,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9.-]+$')][string]$Hostname,
    [Parameter(Mandatory=$true)][string]$IngressClass,
    [string]$TlsSecret = 'kitchen-tls',
    [string]$RancherProject,
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$renderDirectory = Join-Path $repoRoot '.local/rancher-rendered'
New-Item -ItemType Directory -Force -Path $renderDirectory | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'app.yaml'),(Join-Path $PSScriptRoot 'postgres.yaml'),(Join-Path $PSScriptRoot 'ingress.yaml') -Destination $renderDirectory
$appPatch = @(@{op='replace';path='/spec/template/spec/containers/0/image';value=$Image})
$ingressPatch = @(
    @{op='replace';path='/spec/ingressClassName';value=$IngressClass},
    @{op='replace';path='/spec/rules/0/host';value=$Hostname},
    @{op='replace';path='/spec/tls/0/hosts/0';value=$Hostname},
    @{op='replace';path='/spec/tls/0/secretName';value=$TlsSecret}
)
$config = @{apiVersion='kustomize.config.k8s.io/v1beta1';kind='Kustomization';namespace=$Namespace;
    resources=@('app.yaml','postgres.yaml','ingress.yaml');patches=@(
        @{target=@{kind='Deployment';name='kitchen-coordinator'};patch=ConvertTo-Json -InputObject $appPatch -Depth 8 -Compress},
        @{target=@{kind='Ingress';name='kitchen-coordinator'};patch=ConvertTo-Json -InputObject $ingressPatch -Depth 8 -Compress}
    )}
$config | ConvertTo-Json -Depth 15 | Set-Content -Encoding utf8 -LiteralPath (Join-Path $renderDirectory 'kustomization.yaml')
$manifest = Join-Path $renderDirectory 'manifest.yaml'
kubectl kustomize $renderDirectory | Set-Content -Encoding utf8 -LiteralPath $manifest
if ($LASTEXITCODE -ne 0) { throw 'Manifest rendering failed.' }
Write-Output "Rendered $manifest (no secrets)."
if (-not $Apply) { Write-Output 'Render only. Supply -Apply to deploy to the explicit context.'; return }
if ($Hostname.EndsWith('.invalid') -or $Image.Contains('example.invalid')) { throw 'Supply the actual public hostname and pushed registry image.' }
$secretFile = Join-Path $repoRoot '.local/rancher.env'
if (-not (Test-Path -LiteralPath $secretFile)) { throw 'Create the ignored .local/rancher.env as described in docs/deployment.md.' }
kubectl --context $Context cluster-info
if ($LASTEXITCODE -ne 0) { throw 'Cannot reach the selected Rancher cluster.' }
kubectl --context $Context create namespace $Namespace --dry-run=client -o yaml | kubectl --context $Context apply -f -
if ($LASTEXITCODE -ne 0) { throw 'Namespace setup failed.' }
if ($RancherProject) {
    kubectl --context $Context annotate namespace $Namespace "field.cattle.io/projectId=$RancherProject" --overwrite
    if ($LASTEXITCODE -ne 0) { throw 'Rancher project assignment failed.' }
}
kubectl --context $Context -n $Namespace create secret generic kitchen-secrets --from-env-file=$secretFile --dry-run=client -o yaml | kubectl --context $Context -n $Namespace apply -f -
if ($LASTEXITCODE -ne 0) { throw 'Server-side secret setup failed.' }
kubectl --context $Context apply -f $manifest
if ($LASTEXITCODE -ne 0) { throw 'Workload deployment failed.' }
kubectl --context $Context -n $Namespace rollout status statefulset/kitchen-postgres --timeout=300s
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL is not ready; check the cluster storage class and pod events.' }
kubectl --context $Context -n $Namespace rollout status deployment/kitchen-coordinator --timeout=300s
if ($LASTEXITCODE -ne 0) { throw 'App is not ready; check image pull credentials, secrets, and migration logs.' }
Write-Output "Deployment ready. Verify HTTPS/DNS/TLS and run the reviewer smoke at https://$Hostname ."
