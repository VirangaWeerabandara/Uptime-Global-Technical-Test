from sqlalchemy import make_url, text
from sqlalchemy.orm import Session

from app.core.config import get_settings


def test_database_accepts_queries(db_session: Session) -> None:
    assert db_session.scalar(text("SELECT 1")) == 1


def test_tests_use_the_test_database(db_session: Session) -> None:
    database_name = db_session.scalar(text("SELECT current_database()"))

    assert database_name.endswith("_test")
    assert (
        database_name
        != make_url(get_settings().database_url.get_secret_value()).database
    )


def test_server_major_version_matches_docker_compose_and_ci(
    db_session: Session,
) -> None:
    version_num = int(db_session.scalar(text("SHOW server_version_num")))

    assert version_num // 10000 == 18
