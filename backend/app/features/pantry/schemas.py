"""Ingredient, compatible-unit and known-versus-unknown stock validation."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.core.schemas import InputModel
from app.features.pantry.units import ingredient_key, unit_conversion


Quantity = Annotated[Decimal, Field(ge=0, le=Decimal("1000000000000"), max_digits=22, decimal_places=9, allow_inf_nan=False)]


class IngredientInput(InputModel):
    ingredient: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=32)

    @field_validator("ingredient")
    @classmethod
    def validate_ingredient(cls, value):
        ingredient_key(value)
        return value

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value):
        unit_conversion(value)
        return value


class PantryInput(IngredientInput):
    expected_version: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    state: Literal["confirmed", "needs_check"]
    quantity: Quantity | None = None

    @model_validator(mode="after")
    def require_known_quantity(self):
        if self.state == "confirmed" and self.quantity is None:
            raise ValueError("Enter a usable quantity, including 0 for checked and empty.")
        if self.state == "needs_check" and self.quantity is not None:
            raise ValueError("A quantity needing a check must be unknown, not zero.")
        return self
