from collections.abc import Sequence

from psycopg import errors
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.crud.errors import violates
from app.models import User
from app.schemas.user import UserCreate, UserUpdate

# Name given by the naming convention in app/db/base.py.
EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


class EmailAlreadyExistsError(Exception):
    pass


class UserNotFoundError(Exception):
    def __init__(self, user_id: int) -> None:
        super().__init__(f"User {user_id} not found")
        self.user_id = user_id


def _commit(db: Session, user: User) -> None:
    # Read before committing: a failed commit expires the instance.
    user_id = user.id
    try:
        db.commit()
    except StaleDataError as error:
        # The UPDATE matched no row: another request deleted the user after
        # this one loaded it.
        db.rollback()
        raise UserNotFoundError(user_id) from error
    except IntegrityError as error:
        # No "does this email exist?" query first: two concurrent requests could
        # both pass it. The unique constraint is the single source of truth.
        db.rollback()
        if violates(error, errors.UniqueViolation, EMAIL_UNIQUE_CONSTRAINT):
            raise EmailAlreadyExistsError from error
        raise


def create_user(db: Session, data: UserCreate) -> User:
    user = User(**data.model_dump())
    db.add(user)
    _commit(db, user)
    return user


def list_users(db: Session, *, limit: int, offset: int) -> Sequence[User]:
    query = select(User).order_by(User.id).limit(limit).offset(offset)
    return db.scalars(query).all()


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def update_user(db: Session, user: User, data: UserUpdate) -> User:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    _commit(db, user)
    return user


def delete_user(db: Session, user_id: int) -> None:
    # One statement, so a concurrent delete cannot slip in between a lookup
    # and the delete: whichever request deletes the row second matches none.
    # PostgreSQL unassigns the user's tasks in the same statement.
    deleted_id = db.scalar(delete(User).where(User.id == user_id).returning(User.id))
    if deleted_id is None:
        raise UserNotFoundError(user_id)
    db.commit()
