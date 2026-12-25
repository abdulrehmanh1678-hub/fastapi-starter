from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.models.task import Task, TaskPriority, TaskStatus
from app.schemas.common import MAX_ID, CleanStr, ItemId, Page, PageNumber, PageSize
from app.schemas.task import TaskCreate, TaskRead, TaskUpdate
from app.services import tasks as task_service
from app.services.tasks import SortField

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=Page[TaskRead], summary="List tasks with filters and pagination")
def list_tasks(
    user: CurrentUser,
    db: DbSession,
    page: PageNumber = 1,
    size: PageSize = 20,
    status_: Annotated[TaskStatus | None, Query(alias="status")] = None,
    priority: TaskPriority | None = None,
    search: Annotated[CleanStr | None, Query(min_length=1, max_length=100, alias="q")] = None,
    due_before: date | None = None,
    due_after: date | None = None,
    owner_id: Annotated[int | None, Query(ge=1, le=MAX_ID, description="Admins only")] = None,
    sort: SortField = "-created_at",
) -> dict:
    return task_service.list_tasks(
        db,
        user,
        page=page,
        size=size,
        status=status_,
        priority=priority,
        search=search,
        due_before=due_before,
        due_after=due_after,
        owner_id=owner_id,
        sort=sort,
    )


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(data: TaskCreate, user: CurrentUser, db: DbSession) -> Task:
    return task_service.create_task(db, user, data)


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: ItemId, user: CurrentUser, db: DbSession) -> Task:
    return task_service.get_task(db, user, task_id)


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(task_id: ItemId, data: TaskUpdate, user: CurrentUser, db: DbSession) -> Task:
    return task_service.update_task(db, task_service.get_task(db, user, task_id), data)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: ItemId, user: CurrentUser, db: DbSession) -> Response:
    task_service.delete_task(db, task_service.get_task(db, user, task_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
