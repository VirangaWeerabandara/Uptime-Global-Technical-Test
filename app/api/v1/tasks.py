from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import DbSession
from app.api.params import DEFAULT_LIMIT, Limit, Offset, ResourceId
from app.crud import tasks as crud
from app.models import Task
from app.schemas.task import TaskAssignment, TaskCreate, TaskResponse, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])


def get_existing_task(task_id: ResourceId, db: DbSession) -> Task:
    task = crud.get_task(db, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Task {task_id} not found")
    return task


ExistingTask = Annotated[Task, Depends(get_existing_task)]


def user_not_found(error: crud.AssignedUserNotFoundError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"User {error.user_id} not found")


@router.post("", status_code=status.HTTP_201_CREATED)
def create_task(data: TaskCreate, db: DbSession) -> TaskResponse:
    try:
        task = crud.create_task(db, data)
    except crud.AssignedUserNotFoundError as error:
        raise user_not_found(error) from None
    return TaskResponse.model_validate(task)


@router.get("")
def list_tasks(
    db: DbSession, limit: Limit = DEFAULT_LIMIT, offset: Offset = 0
) -> list[TaskResponse]:
    tasks = crud.list_tasks(db, limit=limit, offset=offset)
    return [TaskResponse.model_validate(task) for task in tasks]


@router.get("/{task_id}")
def get_task(task: ExistingTask) -> TaskResponse:
    return TaskResponse.model_validate(task)


@router.patch("/{task_id}")
def update_task(task: ExistingTask, data: TaskUpdate, db: DbSession) -> TaskResponse:
    try:
        task = crud.update_task(db, task, data)
    except crud.AssignedUserNotFoundError as error:
        raise user_not_found(error) from None
    return TaskResponse.model_validate(task)


@router.put("/{task_id}/assignee")
def assign_task(
    task: ExistingTask, data: TaskAssignment, db: DbSession
) -> TaskResponse:
    try:
        task = crud.assign_task(db, task, data.user_id)
    except crud.AssignedUserNotFoundError as error:
        raise user_not_found(error) from None
    return TaskResponse.model_validate(task)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task: ExistingTask, db: DbSession) -> None:
    crud.delete_task(db, task)
