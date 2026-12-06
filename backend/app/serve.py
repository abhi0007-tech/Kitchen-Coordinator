"""Container entry point: migrate under a database lock, then serve one origin."""
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
import uvicorn

from app.database import engine


def prepare():
    config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
    # Multiple starting replicas cannot race the same Alembic revision.
    with engine.begin() as connection:
        connection.execute(text('SELECT pg_advisory_xact_lock(739418207)'))
        config.attributes['connection'] = connection
        command.upgrade(config, 'head')


if __name__ == '__main__':
    prepare()
    uvicorn.run('app.main:app', host='0.0.0.0', port=int(os.getenv('PORT', '8001')))
