"""Production-image smoke using only disposable resources on a local Docker engine.

Run from the repository root: python deploy/smoke.py --image kitchen-coordinator:verify
No platform credentials, existing database volume, or cloud resource is used.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import uuid4

import httpx


POSTGRES_IMAGE = 'postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73'


def docker(*args, check=True):
    result = subprocess.run(['docker', *args], capture_output=True, text=True, timeout=120)
    if check and result.returncode:
        # Only synthetic settings are passed, but avoid dumping full commands.
        raise RuntimeError(f'Local Docker operation failed: {args[0]}')
    return result.stdout.strip()


def local_engine_only():
    endpoint = os.environ.get('DOCKER_HOST') or docker('context', 'inspect', '--format', '{{.Endpoints.docker.Host}}')
    parsed = urlsplit(endpoint)
    if not (parsed.scheme in {'npipe', 'unix'} or
            parsed.scheme == 'tcp' and parsed.hostname in {'localhost', '127.0.0.1', '::1'}):
        raise RuntimeError('Smoke requires a local Docker socket/context; remote Docker targets are refused.')


def wait_for(check, seconds=120):
    end = monotonic() + seconds
    while monotonic() < end:
        if check():
            return
        sleep(.5)
    raise RuntimeError('Disposable smoke service did not become ready in time.')


def run(image, port=8001):
    if not 1 <= port <= 65535:
        raise ValueError('Choose a container port from 1 to 65535.')
    local_engine_only()
    suffix = uuid4().hex[:12]
    network, database, application, volume = [f'kc-smoke-{suffix}-{name}' for name in ['net', 'db', 'app', 'data']]
    names = (network, database, application, volume)
    assert all(re.fullmatch(r'kc-smoke-[0-9a-f]{12}-(net|db|app|data)', name) for name in names)

    def sql(query, db='kitchen_smoke'):
        return docker('exec', database, 'psql', '-U', 'smoke', '-d', db, '-At', '-c', query)

    def database_ready():
        return docker('exec', database, 'pg_isready', '-U', 'smoke', '-d', 'kitchen_smoke', check=False).endswith('accepting connections')

    def start_app(migrate):
        docker('run', '--detach', '--name', application, '--network', network,
               '--publish', f'127.0.0.1::{port}', '--read-only', '--tmpfs', '/tmp',
               '--env', 'DATABASE_URL=postgresql+psycopg://smoke:synthetic_smoke_password@postgres:5432/kitchen_smoke',
               '--env', f'PORT={port}', '--env', 'COOKIE_SECURE=false', '--env', 'LLM_API_KEY=',
               '--env', 'OPENAI_API_KEY=', '--env', 'LLM_REQUIRED=false',
               '--env', 'DEMO_ENABLED=true', '--env', 'DEMO_AI_MODE=demo',
               '--env', 'AI_MODEL_MODE=provider', '--env', f'MIGRATE_ON_STARTUP={migrate}', image)
        host_port = docker('port', application, f'{port}/tcp').rsplit(':', 1)[1]
        return f'http://127.0.0.1:{host_port}'

    def ready(url):
        try:
            return httpx.get(url + '/api/ready', timeout=5).status_code == 200
        except httpx.HTTPError:
            return False

    try:
        docker('network', 'create', network)
        docker('volume', 'create', volume)
        docker('run', '--detach', '--name', database, '--network', network, '--network-alias', 'postgres',
               '--mount', f'type=volume,source={volume},target=/var/lib/postgresql/data',
               '--env', 'POSTGRES_USER=smoke', '--env', 'POSTGRES_PASSWORD=synthetic_smoke_password',
               '--env', 'POSTGRES_DB=kitchen_smoke', POSTGRES_IMAGE)
        wait_for(database_ready)
        url = start_app('true')
        wait_for(lambda: ready(url))
        with httpx.Client(base_url=url, timeout=10) as client:
            page = client.get('/')
            assert page.status_code == 200 and 'Kitchen Coordinator' in page.text
            scripts = re.findall(r'<script[^>]+src="([^"]+)"', page.text)
            assert scripts, 'The image must serve the production React bundle'
            for asset in scripts:
                source = client.get(asset)
                assert source.status_code == 200
                assert not re.search(r'https?://(?:localhost|127\.0\.0\.1|\[::1\])', source.text), 'Production bundle contains a localhost URL'
            assert client.get('/api/health').json() == {'status': 'ok', 'database': 'connected'}
        # This existing smoke confirms both demo roles, AI previews using the
        # deterministic demo provider, saved attendance and 250 → 100 g groceries.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
        from app.demo.smoke import run as reviewer_journey
        reviewer_journey(url)
        rows = sql('SELECT count(*) FROM households')
        tables = ['meal_entries', 'pantry_balances', 'external_order_lines', 'assistant_drafts']
        counts = {table: sql(f'SELECT count(*) FROM {table}') for table in tables}
        revision = sql('SELECT version_num FROM alembic_version')
        assert int(rows) >= 1 and revision
        paths = docker('exec', application, 'python', '-c',
                       "from pathlib import Path; assert not any(Path(p).exists() for p in ['/app/backend/.env','/app/.env','/app/.local']); print('private files absent')")
        assert paths == 'private files absent'
        # Preserve this disposable volume across an outage, just like production.
        docker('stop', database)
        failed = httpx.get(url + '/api/ready', timeout=10)
        assert failed.status_code == 503 and failed.json() == {'status': 'unavailable', 'database': 'unavailable'}
        assert httpx.get(url + '/', timeout=5).status_code == 200
        docker('start', database)
        wait_for(database_ready)
        wait_for(lambda: ready(url))
        assert sql('SELECT count(*) FROM households') == rows
        # Exercise the documented custom-format dump/restore on synthetic data.
        docker('exec', database, 'pg_dump', '-U', 'smoke', '-d', 'kitchen_smoke',
               '--format=custom', '--file=/tmp/kitchen.dump')
        docker('exec', database, 'createdb', '-U', 'smoke', 'kitchen_restore')
        docker('exec', database, 'pg_restore', '-U', 'smoke', '-d', 'kitchen_restore',
               '--exit-on-error', '--single-transaction', '--no-owner', '--no-privileges', '/tmp/kitchen.dump')
        assert sql('SELECT count(*) FROM households', 'kitchen_restore') == rows
        assert all(sql(f'SELECT count(*) FROM {table}', 'kitchen_restore') == count
                   for table, count in counts.items())
        assert sql('SELECT version_num FROM alembic_version', 'kitchen_restore') == revision
        # A release-managed or compatible rollback startup must be able to serve
        # an already migrated database without rerunning Alembic.
        docker('rm', '--force', application)
        url = start_app('false')
        wait_for(lambda: ready(url))
        assert sql('SELECT version_num FROM alembic_version') == revision
        assert sql('SELECT count(*) FROM households') == rows
        print(json.dumps({'production_bundle': 'passed', 'demo_and_groceries': 'passed',
            'database_outage_and_recovery': 'passed', 'dump_restore': 'passed',
            'startup_with_migrations_disabled': 'passed', 'provider': 'offline demo model'}))
    finally:
        # Only UUID-named resources created by this invocation are removed.
        docker('rm', '--force', application, database, check=False)
        docker('volume', 'rm', volume, check=False)
        docker('network', 'rm', network, check=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--port', type=int, default=8001, help='Container PORT; use 10000 to match Render.')
    args = parser.parse_args()
    run(args.image, args.port)
