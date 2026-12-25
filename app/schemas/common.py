from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def not_null(value: Any) -> Any:
    """For partial updates: leaving a field out keeps it, and null is refused where the column can't be empty."""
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
