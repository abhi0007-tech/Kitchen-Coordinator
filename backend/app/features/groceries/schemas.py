"""Manual external-order corrections."""

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field

from app.features.pantry.schemas import IngredientInput, Quantity


class OrderInput(IngredientInput):
    client_key: UUID = Field(default_factory=uuid4)
    outstanding_quantity: Quantity
    expected_arrival: datetime | None = None
    status: Literal["outstanding", "cancelled"] = "outstanding"
