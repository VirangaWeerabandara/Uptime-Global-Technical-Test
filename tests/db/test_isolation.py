import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User


@pytest.mark.parametrize("run", [1, 2])
def test_each_test_starts_with_empty_tables_and_fresh_ids(
    db_session: Session, run: int
) -> None:
    # Runs twice: the second run only passes if the first run's data was removed.
    assert db_session.scalar(select(func.count()).select_from(User)) == 0

    user = User(name=f"User {run}", email="same@example.com")
    db_session.add(user)
    db_session.commit()

    assert user.id == 1
