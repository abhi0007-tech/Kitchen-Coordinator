"""Ordered recipe selection validation."""

from pydantic import Field, field_validator

from app.core.schemas import DinerId, InputModel


class MenuInput(InputModel):
    expected_version: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    recipe_ids: list[DinerId] = Field(max_length=20)

    @field_validator("recipe_ids")
    @classmethod
    def unique_recipes(cls, ids):
        if len(ids) != len(set(ids)):
            raise ValueError("Choose each dish once; every dish serves the whole meal.")
        return ids


class MealSelectionInput(MenuInput):
    expected_version: str = Field(pattern=r'^[a-f0-9]{64}$')
    recipe_ids: list[DinerId] = Field(min_length=1, max_length=3)
