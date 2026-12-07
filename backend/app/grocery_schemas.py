from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import Field, field_validator, model_validator

from app.ingredients import ingredient_key, unit_conversion
from app.schemas import InputModel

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
    state: Literal["confirmed", "needs_check"]
    quantity: Quantity | None = None

    @model_validator(mode="after")
    def require_known_quantity(self):
        if self.state == "confirmed" and self.quantity is None:
            raise ValueError("Enter a usable quantity, including 0 for checked and empty.")
        if self.state == "needs_check" and self.quantity is not None:
            raise ValueError("A quantity needing a check must be unknown, not zero.")
        return self


class OrderInput(IngredientInput):
    client_key: UUID = Field(default_factory=uuid4)
    outstanding_quantity: Quantity
    expected_arrival: datetime | None = None
    status: Literal["outstanding", "cancelled"] = "outstanding"
