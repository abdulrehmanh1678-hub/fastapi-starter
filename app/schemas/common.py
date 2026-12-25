from typing import Annotated, Any

from fastapi import Path, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# The most an INTEGER column holds. SQLite's driver crashes on much larger numbers.
MAX_ID = 2**31 - 1

ItemId = Annotated[int, Path(ge=1, le=MAX_ID)]
PageNumber = Annotated[int, Query(ge=1, le=1_000_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def _no_nul(value: str) -> str:
    if "\0" in value:
        raise ValueError("Can't contain the NUL character")
    return value


# PostgreSQL can't store a NUL in text, and JSON can carry one.
CleanStr = Annotated[str, AfterValidator(_no_nul)]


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
