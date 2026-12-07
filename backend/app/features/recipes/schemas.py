"""Ordered recipe selection validation."""

from pydantic import Field, field_validator

from app.core.schemas import DinerId, InputModel


class MenuInput(InputModel):
    recipe_ids: list[DinerId] = Field(max_length=20)

    @field_validator("recipe_ids")
    @classmethod
    def unique_recipes(cls, ids):
        if len(ids) != len(set(ids)):
            raise ValueError("Choose each dish once; every dish serves the whole meal.")
        return ids
