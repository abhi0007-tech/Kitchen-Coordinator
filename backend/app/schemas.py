from datetime import date, time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator, model_validator

Slot = Literal["breakfast", "lunch", "dinner"]
DietaryTag = Literal["vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free"]
NonNegativeInt = Annotated[StrictInt, Field(ge=0, le=2147483647)]
DinerId = Annotated[StrictInt, Field(gt=0)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginInput(InputModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower()


class RuleInput(InputModel):
    description: str = Field(min_length=1, max_length=500)
    category: Literal["grocery", "weekly_target", "dietary"]
    strictness: Literal["required", "preferred", "target"]
    schedule: Literal["always", "weekdays", "date"] = "always"
    weekdays: list[Annotated[StrictInt, Field(ge=0, le=6)]] = Field(default_factory=list, max_length=7)
    applies_on: date | None = None
    meal_slots: list[Slot] = Field(default_factory=lambda: ["breakfast", "lunch", "dinner"], min_length=1, max_length=3)
    weekly_count: NonNegativeInt | None = None
    required_tags: list[DietaryTag] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.schedule == "weekdays" and not self.weekdays:
            raise ValueError("Choose at least one weekday.")
        if self.schedule == "date" and self.applies_on is None:
            raise ValueError("Choose a date for this rule.")
        if self.category == "weekly_target":
            if self.weekly_count is None or self.strictness != "target" or self.schedule != "always":
                raise ValueError("Weekly targets need a target count and apply each week.")
        elif self.weekly_count is not None or self.strictness == "target":
            raise ValueError("Target counts are only for weekly targets.")
        self.weekdays = sorted(set(self.weekdays)) if self.schedule == "weekdays" else []
        self.applies_on = self.applies_on if self.schedule == "date" else None
        self.meal_slots = list(dict.fromkeys(self.meal_slots))
        self.required_tags = sorted(set(self.required_tags))
        if self.category != "dietary" and self.required_tags:
            raise ValueError("Dietary checks are only for religious or dietary rules.")
        return self


class MealInput(InputModel):
    absent_diner_ids: list[DinerId] = Field(default_factory=list, max_length=1000)
    guest_count: NonNegativeInt = 0
    skipped: StrictBool = False
    is_party: StrictBool = False
    serving_time: time | None = None
    dietary_rule: str = Field(default="", max_length=500)
    dietary_tags: list[DietaryTag] = Field(default_factory=list, max_length=5)

    @field_validator("absent_diner_ids")
    @classmethod
    def unique_diners(cls, ids):
        return sorted(set(ids))

    @model_validator(mode="after")
    def party_needs_time(self):
        if self.is_party and not self.skipped and self.serving_time is None:
            raise ValueError("Choose a serving time for the party.")
        if self.serving_time and self.serving_time.tzinfo is not None:
            raise ValueError("Use a local household serving time without a timezone.")
        return self


class MenuInput(InputModel):
    recipe_ids: list[DinerId] = Field(max_length=20)

    @field_validator("recipe_ids")
    @classmethod
    def unique_recipes(cls, ids):
        if len(ids) != len(set(ids)):
            raise ValueError("Choose each dish once; every dish serves the whole meal.")
        return ids
