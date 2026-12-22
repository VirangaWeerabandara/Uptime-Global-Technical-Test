from enum import StrEnum

import psycopg
import pytest
from psycopg import errors
from sqlalchemy import func, select, text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from app.crud import tasks as tasks_crud
from app.crud import users as users_crud
from app.models import Task, TaskPriority, TaskStatus, User
from app.schemas.task import TaskCreate
from app.schemas.user import UserCreate


def database_error(exc_info: pytest.ExceptionInfo[IntegrityError]) -> psycopg.Error:
    error = exc_info.value.orig
    assert isinstance(error, psycopg.Error)
    return error


def user_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(User))


def test_email_must_be_unique(db_session: Session) -> None:
    db_session.add(User(name="Ada", email="ada@example.com"))
    db_session.commit()

    db_session.add(User(name="Another Ada", email="ada@example.com"))
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()

    error = database_error(exc_info)
    assert isinstance(error, errors.UniqueViolation)
    assert error.diag.constraint_name == "uq_users_email"
    assert user_count(db_session) == 1


def test_email_must_be_stored_lowercase(db_session: Session) -> None:
    db_session.add(User(name="Ada", email="Ada@Example.com"))
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()

    error = database_error(exc_info)
    assert isinstance(error, errors.CheckViolation)
    assert error.diag.constraint_name == "ck_users_email_lowercase"
    assert user_count(db_session) == 0


@pytest.mark.parametrize("name", ["", "   "])
def test_name_cannot_be_blank(db_session: Session, name: str) -> None:
    db_session.add(User(name=name, email="ada@example.com"))
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()

    error = database_error(exc_info)
    assert isinstance(error, errors.CheckViolation)
    assert error.diag.constraint_name == "ck_users_name_not_blank"
    assert user_count(db_session) == 0


@pytest.mark.parametrize("column", ["name", "email"])
def test_required_columns_reject_null(db_session: Session, column: str) -> None:
    values = {"name": "Ada", "email": "ada@example.com", column: None}
    db_session.add(User(**values))
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()

    error = database_error(exc_info)
    assert isinstance(error, errors.NotNullViolation)
    assert error.diag.column_name == column
    assert user_count(db_session) == 0


def test_other_integrity_errors_are_not_reported_as_duplicate_emails(
    db_session: Session,
) -> None:
    # model_construct skips validation, so the blank name reaches the database.
    data = UserCreate.model_construct(name="   ", email="ada@example.com")

    with pytest.raises(IntegrityError) as exc_info:
        users_crud.create_user(db_session, data)

    assert isinstance(database_error(exc_info), errors.CheckViolation)
    # The session was rolled back and is still usable.
    assert user_count(db_session) == 0


@pytest.mark.parametrize("title", ["", "   "])
def test_task_title_cannot_be_blank(db_session: Session, title: str) -> None:
    db_session.add(Task(title=title))
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()

    error = database_error(exc_info)
    assert isinstance(error, errors.CheckViolation)
    assert error.diag.constraint_name == "ck_tasks_title_not_blank"


def test_task_title_is_required(db_session: Session) -> None:
    db_session.add(Task(title=None))
    with pytest.raises(IntegrityError) as exc_info:
        db_session.commit()
    db_session.rollback()

    error = database_error(exc_info)
    assert isinstance(error, errors.NotNullViolation)
    assert error.diag.column_name == "title"


@pytest.mark.parametrize(
    ("enum_type", "enum"),
    [("task_status", TaskStatus), ("task_priority", TaskPriority)],
)
def test_enum_types_have_exactly_the_model_values(
    db_session: Session, enum_type: str, enum: type[StrEnum]
) -> None:
    labels = db_session.scalars(
        text(
            "SELECT enumlabel FROM pg_enum "
            "JOIN pg_type ON pg_type.oid = pg_enum.enumtypid "
            "WHERE typname = :enum_type ORDER BY enumsortorder"
        ),
        {"enum_type": enum_type},
    ).all()

    assert labels == [member.value for member in enum]


@pytest.mark.parametrize("column", ["status", "priority"])
def test_task_enum_columns_reject_unknown_values(
    db_session: Session, column: str
) -> None:
    with pytest.raises(DataError) as exc_info:
        db_session.execute(
            text(f"INSERT INTO tasks (title, {column}) VALUES ('Task', 'URGENT')")
        )
    db_session.rollback()

    assert isinstance(exc_info.value.orig, errors.InvalidTextRepresentation)
    assert db_session.scalar(select(func.count()).select_from(Task)) == 0


def test_other_task_integrity_errors_are_not_reported_as_missing_users(
    db_session: Session,
) -> None:
    # model_construct skips validation, so the blank title reaches the database.
    data = TaskCreate.model_construct(
        title="   ",
        description=None,
        status=TaskStatus.PENDING,
        priority=TaskPriority.MEDIUM,
        assigned_user_id=None,
        due_date=None,
    )

    with pytest.raises(IntegrityError) as exc_info:
        tasks_crud.create_task(db_session, data)

    assert isinstance(database_error(exc_info), errors.CheckViolation)
    assert db_session.scalar(select(func.count()).select_from(Task)) == 0
