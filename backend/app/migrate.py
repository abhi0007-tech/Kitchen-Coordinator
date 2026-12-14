"""One migration entry point shared by startup and optional release jobs."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.util.exc import CommandError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models  # Register shared ORM metadata.
from app.db.session import engine


MIGRATION_LOCK = 739418207  # Preserve the deployed migration lock identity.


def prepare():
    settings = get_settings()
    config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
    with engine.begin() as connection:
        # Migration DDL and lock waits must not inherit the API's 3-second
        # query timeout. SET LOCAL restores the pooled connection at commit.
        connection.execute(text("SELECT set_config('lock_timeout', :timeout, true)"),
                           {'timeout': f'{settings.migration_lock_timeout_seconds}s'})
        connection.execute(text("SELECT set_config('statement_timeout', :timeout, true)"),
                           {'timeout': f'{settings.migration_statement_timeout_seconds}s'})
        connection.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': MIGRATION_LOCK})
        config.attributes['connection'] = connection
        command.upgrade(config, 'head')
        # Insert new catalog entries under the same startup lock and transaction.
        # Existing recipe quantities and saved menus are never overwritten.
        from app.features.recipes.catalog import seed_recipes
        with Session(bind=connection) as db:
            seed_recipes(db)
            db.flush()


def main():
    get_settings().require_database_url()  # Migrations never require an LLM key.
    try:
        prepare()
    except (SQLAlchemyError, CommandError):
        raise SystemExit('Database migration failed. Check database access, migration compatibility and lock availability.') from None
    print('Database migrations complete.')


if __name__ == '__main__':
    main()
