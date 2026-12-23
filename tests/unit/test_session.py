import pytest
from sqlalchemy.orm import Session

from app.db.session import engine, get_db


def test_get_db_yields_a_session_and_closes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dependency = get_db()
    session = next(dependency)

    assert isinstance(session, Session)
    assert session.get_bind() is engine

    closed: list[bool] = []
    monkeypatch.setattr(session, "close", lambda: closed.append(True))
    with pytest.raises(StopIteration):
        next(dependency)

    assert closed == [True]
