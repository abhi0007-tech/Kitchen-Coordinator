"""Household accounts and diners are deliberately separate concepts."""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey,
    ForeignKeyConstraint, Integer, Numeric, String, Text, Time, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Household(Base):
    __tablename__ = "households"
    __table_args__ = (CheckConstraint('per_order_limit >= 0 AND weekly_limit >= 0', name='ck_spending_limits'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", server_default="Asia/Kolkata")
    per_order_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    weekly_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")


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


class Diner(Base):
    __tablename__ = "diners"
    __table_args__ = (UniqueConstraint("id", "household_id", name="uq_diner_household"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    meal_slots: Mapped[list[str]] = mapped_column(JSON)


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


class MealAbsence(Base):
    __tablename__ = "meal_absences"
    __table_args__ = (
        ForeignKeyConstraint(["meal_id", "household_id"], ["meal_entries.id", "meal_entries.household_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["diner_id", "household_id"], ["diners.id", "diners.household_id"], ondelete="CASCADE"),
    )
    meal_id: Mapped[int] = mapped_column(primary_key=True)
    diner_id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(Integer)


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        CheckConstraint("base_servings > 0", name="ck_recipe_servings"),
        CheckConstraint("prep_minutes >= 0 AND cook_minutes >= 0 AND prep_minutes + cook_minutes > 0", name="ck_recipe_minutes"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    dietary_tags: Mapped[list[str]] = mapped_column(JSON)
    base_servings: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    prep_minutes: Mapped[int] = mapped_column(Integer)
    cook_minutes: Mapped[int] = mapped_column(Integer)


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        UniqueConstraint("recipe_id", "position", name="uq_ingredient_position"),
        CheckConstraint("quantity > 0", name="ck_ingredient_quantity"),
        CheckConstraint("position >= 0", name="ck_ingredient_position"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit: Mapped[str] = mapped_column(String(32))


class MealRecipe(Base):
    __tablename__ = "meal_recipes"
    __table_args__ = (
        ForeignKeyConstraint(["meal_id", "household_id"], ["meal_entries.id", "meal_entries.household_id"], ondelete="CASCADE"),
        UniqueConstraint("meal_id", "position", name="uq_menu_position"),
        CheckConstraint("position >= 0", name="ck_menu_position"),
    )
    meal_id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"), primary_key=True)
    household_id: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)


class PantryBalance(Base):
    __tablename__ = "pantry_balances"
    __table_args__ = (
        UniqueConstraint("household_id", "ingredient_key", "unit", name="uq_pantry_household_ingredient_unit"),
        CheckConstraint("state IN ('confirmed', 'needs_check')", name="ck_pantry_state"),
        CheckConstraint("(state = 'confirmed' AND quantity IS NOT NULL AND quantity >= 0) OR (state = 'needs_check' AND quantity IS NULL)", name="ck_pantry_quantity"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), index=True)
    ingredient_key: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(38, 15), nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExternalOrderLine(Base):
    __tablename__ = "external_order_lines"
    __table_args__ = (
        UniqueConstraint("household_id", "client_key", name="uq_order_household_client_key"),
        CheckConstraint("outstanding_quantity >= 0", name="ck_order_quantity"),
        CheckConstraint('ordered_quantity >= 0 AND received_quantity >= 0 AND cancelled_quantity >= 0 AND (actual_cost IS NULL OR actual_cost >= 0)', name='ck_order_history_quantities'),
        CheckConstraint("status IN ('outstanding', 'cancelled')", name="ck_order_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    ingredient_key: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(32))
    outstanding_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15))
    expected_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16))
    purchase_id: Mapped[int | None] = mapped_column(ForeignKey("purchases.id", name='fk_order_purchase'), nullable=True, index=True)
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15), default=0, server_default="0")
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15), default=0, server_default="0")
    cancelled_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15), default=0, server_default="0")
    actual_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)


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


class Purchase(Base):
    __tablename__ = "purchases"
    __table_args__ = (UniqueConstraint("household_id", "client_key", name="uq_purchase_action"),
                     CheckConstraint('amount >= 0', name='ck_purchase_amount'),
                     CheckConstraint("(status = 'proposed' AND committed_at IS NULL) OR (status = 'recorded' AND committed_at IS NOT NULL)", name='ck_purchase_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    payload: Mapped[dict] = mapped_column(JSON)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    meal_id: Mapped[int | None] = mapped_column(ForeignKey("meal_entries.id"), nullable=True, index=True)
    party_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DeliveryReceipt(Base):
    __tablename__ = "delivery_receipts"
    __table_args__ = (UniqueConstraint("household_id", "client_key", name="uq_receipt_action"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    order_id: Mapped[int] = mapped_column(ForeignKey("external_order_lines.id"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MealCompletion(Base):
    __tablename__ = "meal_completions"
    __table_args__ = (UniqueConstraint("household_id", "client_key", name="uq_completion_action"),)
    meal_id: Mapped[int] = mapped_column(ForeignKey("meal_entries.id"), primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    usage: Mapped[list] = mapped_column(JSON)
    payload: Mapped[dict] = mapped_column(JSON)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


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


class MealIngredientCoverage(Base):
    __tablename__ = 'meal_ingredient_coverage'
    __table_args__ = (
        ForeignKeyConstraint(['meal_id', 'household_id'], ['meal_entries.id', 'meal_entries.household_id']),
        UniqueConstraint('meal_id', 'ingredient_key', 'unit', name='uq_meal_ingredient_coverage'),
        CheckConstraint('required_quantity > 0', name='ck_coverage_quantity'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    meal_id: Mapped[int] = mapped_column(Integer)
    household_id: Mapped[int] = mapped_column(Integer, index=True)
    ingredient_key: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(32))
    required_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15))
    requirement_token: Mapped[str] = mapped_column(String(64))
    pantry_token: Mapped[str] = mapped_column(String(64))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
