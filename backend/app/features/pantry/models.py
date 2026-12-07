"""Physical pantry balances and meal-only coverage confirmations."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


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
