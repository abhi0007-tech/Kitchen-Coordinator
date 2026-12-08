"""Container entry point: migrate under a database lock, then serve one origin."""

from alembic.util.exc import CommandError
from sqlalchemy.exc import SQLAlchemyError
import uvicorn

from app.core.config import get_settings
from app.migrate import prepare


if __name__ == '__main__':
    settings = get_settings()
    settings.validate_api()
    try:
        if settings.migrate_on_startup:
            prepare()
    except (SQLAlchemyError, CommandError):
        raise SystemExit('Database initialization failed. Check DATABASE_URL and database availability.') from None
    uvicorn.run('app.main:app', host='0.0.0.0', port=settings.port)
