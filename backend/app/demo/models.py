"""Persisted isolated demo capabilities; shares the application's metadata."""
from datetime import date, datetime
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class DemoSession(Base):
    """A browser capability can switch only its two synthetic identities."""
    __tablename__ = 'demo_sessions'
    __table_args__ = (
        CheckConstraint("active_role IN ('household', 'cook')", name='ck_demo_role'),
        CheckConstraint('owner_id <> cook_id', name='ck_demo_identities'),
    )
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey('households.id'), unique=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id'), unique=True)
    cook_id: Mapped[int] = mapped_column(ForeignKey('users.id'), unique=True)
    active_role: Mapped[str] = mapped_column(String(20))
    friday: Mapped[date] = mapped_column(Date)
    saturday: Mapped[date] = mapped_column(Date)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


