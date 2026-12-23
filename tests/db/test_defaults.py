from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import Task, TaskPriority, TaskStatus, User


def test_user_id_is_generated_by_the_database(db_session: Session) -> None:
    first = User(name="Ada", email="ada@example.com")
    second = User(name="Grace", email="grace@example.com")
    db_session.add_all([first, second])
    db_session.commit()

    assert isinstance(first.id, int)
    assert second.id > first.id


def test_user_created_at_defaults_to_database_time(db_session: Session) -> None:
    before = db_session.scalar(select(func.now()))
    # End this transaction: now() is fixed per transaction, so the insert below
    # must run in a later one to get a later timestamp.
    db_session.commit()

    user = User(name="Ada", email="ada@example.com")
    db_session.add(user)
    db_session.commit()

    after = db_session.scalar(select(func.now()))
    assert user.created_at.utcoffset() is not None
    assert before <= user.created_at <= after


def test_task_defaults_are_set_by_the_database(db_session: Session) -> None:
    # Plain SQL, so only database defaults apply, not anything in the ORM.
    row = db_session.execute(
        text(
            "INSERT INTO tasks (title) VALUES ('Write report') "
            "RETURNING status, priority, description, assigned_user_id, due_date, "
            "created_at, updated_at"
        )
    ).one()
    db_session.commit()

    assert row.status == "PENDING"
    assert row.priority == "MEDIUM"
    assert row.description is None
    assert row.assigned_user_id is None
    assert row.due_date is None
    assert row.created_at.utcoffset() is not None
    assert row.updated_at == row.created_at


def test_task_defaults_load_as_enum_members(db_session: Session) -> None:
    task = Task(title="Write report")
    db_session.add(task)
    db_session.commit()

    assert task.status is TaskStatus.PENDING
    assert task.priority is TaskPriority.MEDIUM


def test_task_updated_at_changes_on_update_but_created_at_does_not(
    db_session: Session,
) -> None:
    task = Task(title="Write report")
    db_session.add(task)
    db_session.commit()
    created_at, first_updated_at = task.created_at, task.updated_at

    task.title = "Write the final report"
    db_session.commit()

    assert task.created_at == created_at
    assert task.updated_at > first_updated_at
