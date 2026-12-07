"""Base recipes, ingredient quantities and ordered selections on a meal."""

from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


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
