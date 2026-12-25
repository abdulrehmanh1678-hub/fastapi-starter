from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.models.task import TaskPriority, TaskStatus
from app.schemas.common import CleanStr, ORMModel, not_null


class TaskBase(BaseModel):
    title: CleanStr = Field(min_length=1, max_length=200)
    description: CleanStr | None = Field(default=None, max_length=10_000)
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: date | None = None


class TaskCreate(TaskBase):
    pass


class TaskUpdate(BaseModel):
    """Partial update: only the fields sent are changed."""

    title: CleanStr | None = Field(default=None, min_length=1, max_length=200)
    description: CleanStr | None = Field(default=None, max_length=10_000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: date | None = None

    _never_empty = field_validator("title", "status", "priority")(not_null)


class TaskRead(ORMModel, TaskBase):
    id: int
    owner_id: int
    created_at: datetime
    updated_at: datetime
