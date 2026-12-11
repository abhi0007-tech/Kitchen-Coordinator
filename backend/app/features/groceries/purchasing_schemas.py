"""Spending, party approval, purchase, receipt and completion validation."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.core.schemas import InputModel
from app.features.pantry.schemas import IngredientInput, Quantity


Money = Annotated[Decimal, Field(ge=0, le=Decimal('99999999999.99'), max_digits=13, decimal_places=2, allow_inf_nan=False)]


class LimitsInput(InputModel):
    per_order_limit: Money
    weekly_limit: Money


class EstimateInput(IngredientInput):
    quantity: Quantity
    estimated_cost: Money | None = None


class PartyInput(InputModel):
    expected_version: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    budget: Money
    estimates: list[EstimateInput] = Field(max_length=100)


class ReviewInput(InputModel):
    version: str = Field(min_length=64, max_length=64)
    decision: Literal['approved', 'changes_requested']
    note: str = Field(default='', max_length=500)
    approved_amount: Money | None = None

    @model_validator(mode='after')
    def require_note(self):
        if self.decision == 'changes_requested' and not self.note:
            raise ValueError('Add a short note describing the requested changes.')
        return self


class PurchaseLineInput(IngredientInput):
    quantity: Quantity = Field(gt=0)
    actual_cost: Money
    expected_arrival: datetime | None = None


class PurchaseInput(InputModel):
    client_key: UUID
    meal_id: int | None = Field(default=None, gt=0)
    lines: list[PurchaseLineInput] = Field(min_length=1, max_length=100)


class PurchaseApproval(InputModel):
    version: str


class ReceiptInput(InputModel):
    client_key: UUID
    quantity: Quantity
    remainder: Literal['expected', 'delayed', 'cancelled'] = 'expected'
    expected_arrival: datetime | None = None


class UsageInput(IngredientInput):
    quantity: Quantity


class CompletionInput(InputModel):
    client_key: UUID
    version: str
    usage: list[UsageInput] = Field(max_length=100)


class PreparedInput(InputModel):
    client_key: UUID
    expected_version: str = Field(pattern=r'^[a-f0-9]{64}$')
