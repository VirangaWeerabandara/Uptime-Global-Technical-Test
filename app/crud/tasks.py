from collections.abc import Sequence

from psycopg import errors
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.crud.errors import violates
from app.models import Task, TaskPriority, TaskStatus
from app.schemas.task import TaskCreate, TaskUpdate

# Name given by the naming convention in app/db/base.py.
ASSIGNED_USER_FOREIGN_KEY = "fk_tasks_assigned_user_id_users"


class TaskNotFoundError(Exception):
    def __init__(self, task_id: int) -> None:
        super().__init__(f"Task {task_id} not found")
        self.task_id = task_id


class AssignedUserNotFoundError(Exception):
    def __init__(self, user_id: int | None) -> None:
        super().__init__(f"User {user_id} not found")
        self.user_id = user_id


def _commit(db: Session, task: Task) -> None:
    # Read before committing: a failed commit expires the instance.
    task_id, assigned_user_id = task.id, task.assigned_user_id
    try:
        db.commit()
    except StaleDataError as error:
        # The UPDATE matched no row: another request deleted the task after
        # this one loaded it.
        db.rollback()
        raise TaskNotFoundError(task_id) from error
    except IntegrityError as error:
        # The foreign key is the user check: no separate lookup that a
        # concurrent user delete could invalidate before the write.
        db.rollback()
        if violates(error, errors.ForeignKeyViolation, ASSIGNED_USER_FOREIGN_KEY):
            raise AssignedUserNotFoundError(assigned_user_id) from error
        raise


def create_task(db: Session, data: TaskCreate) -> Task:
    task = Task(**data.model_dump())
    db.add(task)
    _commit(db, task)
    return task


def list_tasks(
    db: Session,
    *,
    limit: int,
    offset: int,
    status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    assigned_user_id: int | None = None,
) -> Sequence[Task]:
    """Tasks matching every filter given, ordered by id. None means "any"."""
    query = select(Task)
    if status is not None:
        query = query.where(Task.status == status)
    if priority is not None:
        query = query.where(Task.priority == priority)
    if assigned_user_id is not None:
        query = query.where(Task.assigned_user_id == assigned_user_id)
    query = query.order_by(Task.id).limit(limit).offset(offset)
    return db.scalars(query).all()


def get_task(db: Session, task_id: int) -> Task | None:
    return db.get(Task, task_id)


def update_task(db: Session, task: Task, data: TaskUpdate) -> Task:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    _commit(db, task)
    return task


def assign_task(db: Session, task: Task, user_id: int | None) -> Task:
    task.assigned_user_id = user_id
    _commit(db, task)
    return task


def delete_task(db: Session, task_id: int) -> None:
    # One statement, so a concurrent delete cannot slip in between a lookup
    # and the delete: whichever request deletes the row second matches none.
    deleted_id = db.scalar(delete(Task).where(Task.id == task_id).returning(Task.id))
    if deleted_id is None:
        raise TaskNotFoundError(task_id)
    db.commit()
