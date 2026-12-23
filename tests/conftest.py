import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Protocol

import pytest
from alembic import command
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine, delete, make_url, text
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401  (registers every model on Base.metadata)
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import Task, User
from tests.alembic_helpers import PROJECT_ROOT, alembic_config


class RaceWithDelete(Protocol):
    def __call__[T](
        self, model: type[Task] | type[User], row_id: int, request: Callable[[], T]
    ) -> T: ...


class DatabaseTestSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    test_database_url: str


def truncate_all_tables(engine: Engine) -> None:
    table_names = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(
            text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE")
        )


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = make_url(DatabaseTestSettings().test_database_url)
    # Tests delete data, so refuse anything that is not clearly a test database.
    if not (url.database or "").endswith("_test"):
        pytest.exit(
            f"TEST_DATABASE_URL must name a database ending in _test, "
            f"got {url.database!r}",
            returncode=1,
        )

    test_engine = create_engine(url)
    with test_engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")

    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    """A session on the test database. Every table is emptied afterwards.

    Tests commit for real instead of rolling back one outer transaction, because
    PostgreSQL's now() is fixed for a whole transaction and timestamp tests
    need separate transactions.
    """
    with Session(engine) as session:
        yield session
    truncate_all_tables(engine)


@pytest.fixture
def client(engine: Engine, db_session: Session) -> Iterator[TestClient]:
    """Test client whose requests use the test database.

    Depends on db_session so every table is emptied after the test.
    """
    test_sessions = sessionmaker(bind=engine)

    def get_test_db() -> Iterator[Session]:
        with test_sessions() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_db] = get_test_db
    with TestClient(app) as test_client:
        yield test_client


def _a_query_is_waiting_for_a_lock(engine: Engine) -> bool:
    # A new transaction each time: pg_stat_activity is fixed within one.
    with engine.connect() as connection:
        return bool(
            connection.scalar(
                text(
                    "SELECT EXISTS (SELECT FROM pg_stat_activity "
                    "WHERE datname = current_database() AND wait_event_type = 'Lock')"
                )
            )
        )


@pytest.fixture
def race_with_delete(engine: Engine) -> RaceWithDelete:
    """Run a request that loses a race with another transaction deleting a row.

    The other transaction deletes the row first, but commits only once the
    request is blocked waiting for that row's lock. The request has already
    read the row by then, so it sees the row vanish between its read and its
    write, every time, with no sleeps.
    """

    def _race_with_delete[T](
        model: type[Task] | type[User], row_id: int, request: Callable[[], T]
    ) -> T:
        # The pool is entered first so it exits last: closing the connection
        # rolls back and releases the lock before the pool waits for the thread.
        with ThreadPoolExecutor(max_workers=1) as pool, engine.connect() as other:
            other.execute(delete(model).where(model.id == row_id))
            result = pool.submit(request)
            deadline = time.monotonic() + 5
            while not (result.done() or _a_query_is_waiting_for_a_lock(engine)):
                if time.monotonic() > deadline:
                    pytest.fail("The request never waited for the deleted row")
                time.sleep(0.01)
            other.commit()
            return result.result(timeout=10)

    return _race_with_delete


@pytest.fixture
def create_user(db_session: Session) -> Callable[..., User]:
    """Insert a user directly in the database, bypassing the API."""
    count = 0

    def _create_user(name: str | None = None, email: str | None = None) -> User:
        nonlocal count
        count += 1
        user = User(
            name=name or f"User {count}",
            email=email or f"user{count}@example.com",
        )
        db_session.add(user)
        db_session.commit()
        return user

    return _create_user


@pytest.fixture
def create_task(db_session: Session) -> Callable[..., Task]:
    """Insert a task directly in the database, bypassing the API and its rules."""
    count = 0

    def _create_task(**fields: Any) -> Task:
        nonlocal count
        count += 1
        task = Task(**{"title": f"Task {count}", **fields})
        db_session.add(task)
        db_session.commit()
        return task

    return _create_task
