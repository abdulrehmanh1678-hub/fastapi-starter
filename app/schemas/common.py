import re
from typing import Annotated, Any

from fastapi import Path, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# The most an INTEGER column holds. SQLite's driver crashes on much larger numbers.
MAX_ID = 2**31 - 1

ItemId = Annotated[int, Path(ge=1, le=MAX_ID)]
PageNumber = Annotated[int, Query(ge=1, le=1_000_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


# JSON can carry both of these: NUL, which PostgreSQL can't store, and half of an emoji, which nothing can.
_UNSTORABLE = re.compile("[\\0\\ud800-\\udfff]")


def _storable(value: str) -> str:
    if _UNSTORABLE.search(value):
        raise ValueError("Has a character that can't be stored")
    return value


CleanStr = Annotated[str, AfterValidator(_storable)]


def not_null(value: Any) -> Any:
    """For partial updates: a field left out stays as it is, and null is refused where it can't be empty."""
    if value is None:
        raise ValueError("Can't be null. Leave the field out to keep it as it is")
    return value


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int = Field(description="Total number of matching items")
    page: int
    size: int
    pages: int


class Message(BaseModel):
    detail: str
