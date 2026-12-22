from collections.abc import Callable

import psycopg
import pytest
from psycopg import errors
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Task, User

CreateUser = Callable[..., User]


def add_task(db_session: Session, assigned_user_id: int | None) -> Task:
    task = Task(title="Write report", assigned_user_id=assigned_user_id)
    db_session.add(task)
    db_session.commit()
    return task


def test_deleting_a_user_keeps_their_tasks_and_unassigns_them(
    db_session: Session, create_user: CreateUser
) -> None:
    user = create_user()
    other_user = create_user()
    task = add_task(db_session, user.id)
    other_task = add_task(db_session, other_user.id)

    # Same call the API makes; the database applies ON DELETE SET NULL.
    db_session.delete(user)
    db_session.commit()

    db_session.expire_all()
    assert db_session.get(Task, task.id) is not None
    assert task.assigned_user_id is None
    assert other_task.assigned_user_id == other_user.id


def test_on_delete_set_null_is_enforced_by_the_database(
    db_session: Session, create_user: CreateUser
) -> None:
    user = create_user()
    task = add_task(db_session, user.id)

    db_session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    db_session.commit()

    assigned_user_id = db_session.scalar(
        text("SELECT assigned_user_id FROM tasks WHERE id = :id"), {"id": task.id}
    )
    assert assigned_user_id is None


def test_task_cannot_reference_a_missing_user(db_session: Session) -> None:
    db_session.add(Task(title="Write report", assigned_user_id=999))
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()

    error = exc_info.value.orig
    assert isinstance(error, psycopg.Error)
    assert isinstance(error, errors.ForeignKeyViolation)
    assert error.diag.constraint_name == "fk_tasks_assigned_user_id_users"
