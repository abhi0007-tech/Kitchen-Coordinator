"""One shared SQLAlchemy engine, ORM base and request-scoped sessions."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session

from app.core.config import get_settings


engine = create_engine(
    get_settings().require_database_url(),
    pool_pre_ping=True,
    pool_timeout=3,
    connect_args={
        "connect_timeout": 3,
        "options": "-c statement_timeout=3000",
    },
    hide_parameters=True,
)


class Base(DeclarativeBase):
    """Shared model metadata for the application and Alembic."""


def get_db():
    with Session(engine) as session:
        yield session
