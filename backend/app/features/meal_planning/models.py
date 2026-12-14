"""One meal plan with attendance, rules, party reviews and completion records."""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class FoodRule(Base):
    __tablename__ = "food_rules"
    __table_args__ = (
        CheckConstraint("category IN ('grocery', 'weekly_target', 'dietary')", name="ck_rule_category"),
        CheckConstraint("strictness IN ('required', 'preferred', 'target')", name="ck_rule_strictness"),
        CheckConstraint("schedule IN ('always', 'weekdays', 'date')", name="ck_rule_schedule"),
        CheckConstraint("weekly_count IS NULL OR weekly_count >= 0", name="ck_rule_weekly_count"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(String(500))
    category: Mapped[str] = mapped_column(String(20))
    strictness: Mapped[str] = mapped_column(String(20))
    schedule: Mapped[str] = mapped_column(String(20))
    weekdays: Mapped[list[int]] = mapped_column(JSON)
    applies_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    meal_slots: Mapped[list[str]] = mapped_column(JSON)
    weekly_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    required_tags: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")


class MealEntry(Base):
    __tablename__ = "meal_entries"
    __table_args__ = (
        UniqueConstraint("household_id", "meal_date", "slot", name="uq_meal_household_date_slot"),
        UniqueConstraint("id", "household_id", name="uq_meal_household"),
        CheckConstraint("slot IN ('breakfast', 'lunch', 'dinner')", name="ck_meal_slot"),
        CheckConstraint("guest_count >= 0", name="ck_meal_guest_count"),
        CheckConstraint('request_revision >= 0', name='ck_meal_request_revision'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), index=True)
    meal_date: Mapped[date] = mapped_column(Date)
    slot: Mapped[str] = mapped_column(String(12))
    skipped: Mapped[bool] = mapped_column(Boolean, default=False)
    guest_count: Mapped[int] = mapped_column(Integer, default=0)
    is_party: Mapped[bool] = mapped_column(Boolean, default=False)
    serving_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    dietary_rule: Mapped[str] = mapped_column(Text, default="")
    dietary_tags: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_recipe_ids: Mapped[list[int]] = mapped_column(JSON, default=list, server_default="[]")
    request_revision: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    request_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DishRequestSeen(Base):
    __tablename__ = 'dish_request_seen'
    __table_args__ = (CheckConstraint('request_revision > 0', name='ck_seen_request_revision'),)
    meal_id: Mapped[int] = mapped_column(ForeignKey('meal_entries.id', ondelete='CASCADE'), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    request_revision: Mapped[int] = mapped_column(Integer)


class MealAbsence(Base):
    __tablename__ = "meal_absences"
    __table_args__ = (
        ForeignKeyConstraint(["meal_id", "household_id"], ["meal_entries.id", "meal_entries.household_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["diner_id", "household_id"], ["diners.id", "diners.household_id"], ondelete="CASCADE"),
    )
    meal_id: Mapped[int] = mapped_column(primary_key=True)
    diner_id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(Integer)


class PartyPlan(Base):
    __tablename__ = "party_plans"
    __table_args__ = (CheckConstraint('budget >= 0', name='ck_party_budget'),)
    meal_id: Mapped[int] = mapped_column(ForeignKey("meal_entries.id"), primary_key=True)
    budget: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    estimates: Mapped[list] = mapped_column(JSON)


class PartyReview(Base):
    __tablename__ = "party_reviews"
    __table_args__ = (UniqueConstraint("meal_id", "version", name="uq_party_review_version"),
                     CheckConstraint("status IN ('submitted', 'approved', 'changes_requested')", name='ck_party_review_status'),
                     CheckConstraint('approved_amount IS NULL OR approved_amount >= 0', name='ck_party_approved_amount'))
    id: Mapped[int] = mapped_column(primary_key=True)
    meal_id: Mapped[int] = mapped_column(ForeignKey("meal_entries.id"), index=True)
    version: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(String(500), default="")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)


class MealCompletion(Base):
    __tablename__ = "meal_completions"
    __table_args__ = (UniqueConstraint("household_id", "client_key", name="uq_completion_action"),)
    meal_id: Mapped[int] = mapped_column(ForeignKey("meal_entries.id"), primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    usage: Mapped[list] = mapped_column(JSON)
    payload: Mapped[dict] = mapped_column(JSON)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
