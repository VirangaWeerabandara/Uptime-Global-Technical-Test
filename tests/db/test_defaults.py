from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User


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
