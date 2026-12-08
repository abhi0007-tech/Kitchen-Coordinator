"""Private, versioned assistant drafts scoped to user and household."""

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class AssistantDraft(Base):
    __tablename__ = 'assistant_drafts'
    __table_args__ = (
        UniqueConstraint('household_id', 'user_id', 'client_key', name='uq_assistant_request'),
        CheckConstraint("status IN ('clarifying', 'preview', 'confirmed', 'discarded')", name='ck_assistant_status'),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey('households.id'), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(16))
    anchor_date: Mapped[date] = mapped_column(Date)
    context: Mapped[dict] = mapped_column(JSON)
    messages: Mapped[list] = mapped_column(JSON)
    intent: Mapped[dict] = mapped_column(JSON)
    proposal: Mapped[dict] = mapped_column(JSON)
    preview: Mapped[dict] = mapped_column(JSON)
    base_token: Mapped[str] = mapped_column(String(64), default='')
    version: Mapped[str] = mapped_column(String(64), default='')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AIUsageWindow(Base):
    """Conservative hourly HTTP-attempt reservations, shared by API replicas.

    Scope keys contain only internal IDs (or 'global'), never kitchen text.
    No foreign keys: metering commits independently of a draft transaction.
    """
    __tablename__ = 'ai_usage_windows'
    __table_args__ = (CheckConstraint('reserved_calls >= 0', name='ck_ai_reserved_calls'),)
    scope_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    reserved_calls: Mapped[int] = mapped_column(Integer)
