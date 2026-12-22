from collections.abc import Sequence

from psycopg import errors
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.crud.errors import violates
from app.models import Task, TaskPriority, TaskStatus
from app.schemas.task import TaskCreate, TaskUpdate

# Name given by the naming convention in app/db/base.py.
ASSIGNED_USER_FOREIGN_KEY = "fk_tasks_assigned_user_id_users"


class AssignedUserNotFoundError(Exception):
    def __init__(self, user_id: int | None) -> None:
        super().__init__(f"User {user_id} not found")
        self.user_id = user_id


def _commit(db: Session, assigned_user_id: int | None) -> None:
    # The foreign key is the user check: no separate lookup that a concurrent
    # user delete could invalidate before the write.
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if violates(error, errors.ForeignKeyViolation, ASSIGNED_USER_FOREIGN_KEY):
            raise AssignedUserNotFoundError(assigned_user_id) from error
        raise


def create_task(db: Session, data: TaskCreate) -> Task:
    task = Task(**data.model_dump())
    db.add(task)
    _commit(db, data.assigned_user_id)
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
    _commit(db, task.assigned_user_id)
    return task


def assign_task(db: Session, task: Task, user_id: int | None) -> Task:
    task.assigned_user_id = user_id
    _commit(db, user_id)
    return task


def delete_task(db: Session, task: Task) -> None:
    db.delete(task)
    db.commit()
