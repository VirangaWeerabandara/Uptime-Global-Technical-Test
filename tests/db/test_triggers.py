from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Task, User

CreateUser = Callable[..., User]
CreateTask = Callable[..., Task]

# Far in the past, so any change made by the trigger is unmistakable.
OLD_TIMESTAMP = datetime(2020, 1, 1, tzinfo=UTC)


def updated_at(db_session: Session, task_id: int) -> datetime:
    return db_session.scalar(
        text("SELECT updated_at FROM tasks WHERE id = :id"), {"id": task_id}
    )


def insert_old_task(db_session: Session, assigned_user_id: int | None = None) -> int:
    task_id = db_session.scalar(
        text(
            "INSERT INTO tasks (title, assigned_user_id, updated_at) "
            "VALUES ('Write report', :user_id, :updated_at) RETURNING id"
        ),
        {"user_id": assigned_user_id, "updated_at": OLD_TIMESTAMP},
    )
    db_session.commit()
    return task_id


def test_plain_sql_update_sets_updated_at(db_session: Session) -> None:
    task_id = insert_old_task(db_session)

    db_session.execute(
        text("UPDATE tasks SET title = 'Renamed' WHERE id = :id"), {"id": task_id}
    )
    db_session.commit()

    assert updated_at(db_session, task_id) > OLD_TIMESTAMP


def test_update_that_changes_nothing_keeps_updated_at(db_session: Session) -> None:
    task_id = insert_old_task(db_session)

    db_session.execute(
        text("UPDATE tasks SET title = title WHERE id = :id"), {"id": task_id}
    )
    db_session.commit()

    assert updated_at(db_session, task_id) == OLD_TIMESTAMP


def test_client_supplied_updated_at_is_replaced(db_session: Session) -> None:
    task_id = insert_old_task(db_session)

    db_session.execute(
        text("UPDATE tasks SET updated_at = '1999-01-01Z' WHERE id = :id"),
        {"id": task_id},
    )
    db_session.commit()

    assert updated_at(db_session, task_id) > OLD_TIMESTAMP


def test_on_delete_set_null_sets_updated_at(
    db_session: Session, create_user: CreateUser
) -> None:
    user = create_user()
    task_id = insert_old_task(db_session, assigned_user_id=user.id)

    db_session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    db_session.commit()

    assigned_user_id = db_session.scalar(
        text("SELECT assigned_user_id FROM tasks WHERE id = :id"), {"id": task_id}
    )
    assert assigned_user_id is None
    assert updated_at(db_session, task_id) > OLD_TIMESTAMP
