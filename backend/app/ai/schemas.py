"""Structured model outputs and assistant request validation."""

from datetime import date, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StrictBool, StrictInt, field_validator, model_validator

from app.core.schemas import DietaryTag, DinerId, InputModel, Slot
from app.features.groceries.purchasing_schemas import Money
from app.features.pantry.schemas import Quantity
from app.features.pantry.units import unit_conversion


class Clarification(Exception):
    def __init__(self, question):
        self.question = question
        super().__init__(question)


Name = Annotated[str, Field(min_length=1, max_length=100)]


class MealTarget(InputModel):
    date_text: str = Field(min_length=1, max_length=40)
    slot: Slot | None = None


class MealRequest(MealTarget):
    absent_names: list[Name] = Field(default_factory=list, max_length=100)
    present_names: list[Name] = Field(default_factory=list, max_length=100)
    count: StrictInt | None = Field(default=None, ge=0, le=10000)
    count_kind: Literal['additional', 'total', 'ambiguous'] | None = None
    serving_time: time | None = None
    dietary_rule: str | None = Field(default=None, max_length=500)
    dietary_tags: list[DietaryTag] | None = Field(default=None, max_length=5)
    budget: Money | None = None
    skipped: StrictBool | None = None
    is_party: StrictBool | None = None


class MenuRequest(MealTarget):
    desired_servings: StrictInt | None = Field(default=None, gt=0, le=10000)
    # A menu preference may require a non-vegetarian main without requiring
    # every accompaniment to contain meat. Meal-level hard tags stay unchanged.
    dietary_tags: list[DietaryTag | Literal['non_vegetarian']] = Field(default_factory=list, max_length=6)
    available_minutes: StrictInt | None = Field(default=None, gt=0, le=1440)
    unavailable_ingredients: list[Name] = Field(default_factory=list, max_length=30)


class PantryObservation(InputModel):
    kind: Literal['measured', 'empty', 'coverage', 'receipt']
    ingredient: str = Field(min_length=1, max_length=100)
    quantity: Quantity | None = None
    unit: str | None = Field(default=None, max_length=32)
    date_text: str | None = Field(default=None, max_length=40)
    slot: Slot | None = None
    order_reference: str | None = Field(default=None, max_length=100)

    @field_validator('unit')
    @classmethod
    def valid_unit(cls, value):
        if value is not None:
            unit_conversion(value)
        return value


class Extraction(InputModel):
    meals: list[MealRequest] = Field(default_factory=list, max_length=10)
    menu_requests: list[MenuRequest] = Field(default_factory=list, max_length=10)
    pantry: list[PantryObservation] = Field(default_factory=list, max_length=30)
    question: str | None = Field(default=None, max_length=500)


class MenuSuggestion(MealTarget):
    recipe_ids: list[DinerId] = Field(default_factory=list, max_length=20)
    # Retained for saved drafts and the existing manual draft editor.
    recipe_names: list[Name] = Field(default_factory=list, max_length=20)
    reason: str = Field(min_length=1, max_length=1000)

    @model_validator(mode='after')
    def one_catalog_reference(self):
        if bool(self.recipe_ids) == bool(self.recipe_names):
            raise ValueError('Select recipes using either catalog IDs or names, never both.')
        return self


class MenuOutput(InputModel):
    menus: list[MenuSuggestion] = Field(default_factory=list, max_length=10)


class AssistantIntent(Extraction):
    menus: list[MenuSuggestion] = Field(default_factory=list, max_length=10)


class AssistantContext(InputModel):
    surface: Literal['calendar', 'meal', 'pantry']
    meal_date: date | None = None
    slot: Slot | None = None


class MessageInput(InputModel):
    client_key: UUID
    message: str = Field(min_length=1, max_length=4000)
    context: AssistantContext


class ReplyInput(InputModel):
    version: str
    client_key: UUID
    message: str = Field(min_length=1, max_length=4000)


class EditInput(InputModel):
    version: str
    intent: AssistantIntent


class ConfirmInput(InputModel):
    version: str
