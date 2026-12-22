from datetime import date
from typing import Any, Literal

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.task import Task, TaskPriority, TaskStatus
from app.models.user import User
from app.schemas.task import TaskCreate, TaskUpdate
from app.services.pagination import paginate

SortField = Literal[
    "created_at", "-created_at", "due_date", "-due_date", "priority", "-priority", "title", "-title"
]


def _visible(user: User) -> Select[tuple[Task]]:
    stmt = select(Task)
    if not user.is_admin:
        stmt = stmt.where(Task.owner_id == user.id)
    return stmt


def list_tasks(
    db: Session,
    user: User,
    *,
    page: int,
    size: int,
    status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    search: str | None = None,
    due_before: date | None = None,
    due_after: date | None = None,
    owner_id: int | None = None,
    sort: SortField = "-created_at",
) -> dict[str, Any]:
    stmt = _visible(user)
    if status:
        stmt = stmt.where(Task.status == status)
    if priority:
        stmt = stmt.where(Task.priority == priority)
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(func.lower(Task.title).like(pattern), func.lower(Task.description).like(pattern))
        )
    if due_before:
        stmt = stmt.where(Task.due_date <= due_before)
    if due_after:
        stmt = stmt.where(Task.due_date >= due_after)
    if owner_id is not None and user.is_admin:
        stmt = stmt.where(Task.owner_id == owner_id)

    column = getattr(Task, sort.lstrip("-"))
    stmt = stmt.order_by(column.desc() if sort.startswith("-") else column.asc(), Task.id.asc())
    return paginate(db, stmt, page, size)


def get_task(db: Session, user: User, task_id: int) -> Task:
    task = db.get(Task, task_id)
    # Return 404 (not 403) for other users' tasks so IDs can't be probed.
    if task is None or (not user.is_admin and task.owner_id != user.id):
        raise NotFoundError("Task not found")
    return task


def create_task(db: Session, user: User, data: TaskCreate) -> Task:
    task = Task(**data.model_dump(), owner_id=user.id)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def update_task(db: Session, task: Task, data: TaskUpdate) -> Task:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, task: Task) -> None:
    db.delete(task)
    db.commit()
