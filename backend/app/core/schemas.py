"""Shared strict input types used by the feature schemas."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt


Slot = Literal["breakfast", "lunch", "dinner"]


DietaryTag = Literal["vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free"]


NonNegativeInt = Annotated[StrictInt, Field(ge=0, le=2147483647)]


DinerId = Annotated[StrictInt, Field(gt=0)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
