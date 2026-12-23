from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import DbSession
from app.api.params import ResourceId, TaskListParams
from app.api.responses import Responses, error_response
from app.crud import tasks as crud
from app.models import Task
from app.schemas.task import TaskAssignment, TaskCreate, TaskResponse, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])

TASK_NOT_FOUND: Responses = {404: error_response("The task does not exist.")}
USER_NOT_FOUND: Responses = {404: error_response("The assigned user does not exist.")}
TASK_OR_USER_NOT_FOUND: Responses = {
    404: error_response("The task or the assigned user does not exist.")
}


def task_not_found(task_id: int) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"Task {task_id} not found")


def user_not_found(error: crud.AssignedUserNotFoundError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"User {error.user_id} not found")


def get_existing_task(task_id: ResourceId, db: DbSession) -> Task:
    task = crud.get_task(db, task_id)
    if task is None:
        raise task_not_found(task_id)
    return task


ExistingTask = Annotated[Task, Depends(get_existing_task)]


@router.post("", status_code=status.HTTP_201_CREATED, responses=USER_NOT_FOUND)
def create_task(data: TaskCreate, db: DbSession) -> TaskResponse:
    try:
        task = crud.create_task(db, data)
    except crud.AssignedUserNotFoundError as error:
        raise user_not_found(error) from None
    return TaskResponse.model_validate(task)


@router.get("")
def list_tasks(
    db: DbSession, params: Annotated[TaskListParams, Query()]
) -> list[TaskResponse]:
    tasks = crud.list_tasks(
        db,
        limit=params.limit,
        offset=params.offset,
        status=params.status,
        priority=params.priority,
        assigned_user_id=params.assigned_user_id,
    )
    return [TaskResponse.model_validate(task) for task in tasks]


@router.get("/{task_id}", responses=TASK_NOT_FOUND)
def get_task(task: ExistingTask) -> TaskResponse:
    return TaskResponse.model_validate(task)


@router.patch("/{task_id}", responses=TASK_OR_USER_NOT_FOUND)
def update_task(task: ExistingTask, data: TaskUpdate, db: DbSession) -> TaskResponse:
    try:
        task = crud.update_task(db, task, data)
    except crud.TaskNotFoundError as error:
        raise task_not_found(error.task_id) from None
    except crud.AssignedUserNotFoundError as error:
        raise user_not_found(error) from None
    return TaskResponse.model_validate(task)


@router.put("/{task_id}/assignee", responses=TASK_OR_USER_NOT_FOUND)
def assign_task(
    task: ExistingTask, data: TaskAssignment, db: DbSession
) -> TaskResponse:
    try:
        task = crud.assign_task(db, task, data.user_id)
    except crud.TaskNotFoundError as error:
        raise task_not_found(error.task_id) from None
    except crud.AssignedUserNotFoundError as error:
        raise user_not_found(error) from None
    return TaskResponse.model_validate(task)


@router.delete(
    "/{task_id}", status_code=status.HTTP_204_NO_CONTENT, responses=TASK_NOT_FOUND
)
def delete_task(task_id: ResourceId, db: DbSession) -> None:
    try:
        crud.delete_task(db, task_id)
    except crud.TaskNotFoundError:
        raise task_not_found(task_id) from None
