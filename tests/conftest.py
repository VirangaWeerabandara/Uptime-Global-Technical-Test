from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.orm import Session

from app.main import create_app

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class DatabaseTestSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    test_database_url: str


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
    alembic_config = Config(str(PROJECT_ROOT / "alembic.ini"))
    with test_engine.begin() as connection:
        alembic_config.attributes["connection"] = connection
        command.upgrade(alembic_config, "head")

    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client
