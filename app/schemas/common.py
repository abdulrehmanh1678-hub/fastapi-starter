from pydantic import BaseModel, ConfigDict, Field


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
