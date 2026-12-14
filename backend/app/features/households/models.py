"""Household accounts, memberships and diners; cooks are not counted as diners."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Household(Base):
    __tablename__ = "households"
    __table_args__ = (CheckConstraint('per_order_limit >= 0 AND weekly_limit >= 0', name='ck_spending_limits'),
                      CheckConstraint("grocery_purchaser IN ('cook', 'household')", name='ck_household_purchaser'))
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", server_default="Asia/Kolkata")
    per_order_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    weekly_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    meal_times: Mapped[dict] = mapped_column(JSON, default=dict, server_default='{}')
    grocery_purchaser: Mapped[str] = mapped_column(String(20), default='cook', server_default='cook')


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(256))


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (CheckConstraint("role IN ('household', 'cook')", name="ck_membership_role"),)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(20))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Diner(Base):
    __tablename__ = "diners"
    __table_args__ = (UniqueConstraint("id", "household_id", name="uq_diner_household"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    meal_slots: Mapped[list[str]] = mapped_column(JSON)
