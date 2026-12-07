"""Container entry point: migrate under a database lock, then serve one origin."""

from app.db import models  # Register all tables for CLI use.
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
import uvicorn

from app.db.session import engine
from app.core.config import get_settings


def prepare():
    config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
    # Multiple starting replicas cannot race the same Alembic revision.
    with engine.begin() as connection:
        connection.execute(text('SELECT pg_advisory_xact_lock(739418207)'))
        config.attributes['connection'] = connection
        command.upgrade(config, 'head')


if __name__ == '__main__':
    settings = get_settings()
    settings.validate_api()
    try:
        prepare()
    except SQLAlchemyError:
        raise SystemExit('Database initialization failed. Check DATABASE_URL and database availability.') from None
    uvicorn.run('app.main:app', host='0.0.0.0', port=settings.port)
