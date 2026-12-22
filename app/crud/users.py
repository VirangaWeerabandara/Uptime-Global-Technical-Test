from collections.abc import Sequence

from psycopg import errors
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User
from app.schemas.user import UserCreate, UserUpdate

# Name given by the naming convention in app/db/base.py.
EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


class EmailAlreadyExistsError(Exception):
    pass


def _is_duplicate_email(error: IntegrityError) -> bool:
    cause = error.orig
    return (
        isinstance(cause, errors.UniqueViolation)
        and cause.diag.constraint_name == EMAIL_UNIQUE_CONSTRAINT
    )


def _commit(db: Session) -> None:
    # No "does this email exist?" query first: two concurrent requests could
    # both pass it. The unique constraint is the single source of truth.
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if _is_duplicate_email(error):
            raise EmailAlreadyExistsError from error
        raise


def create_user(db: Session, data: UserCreate) -> User:
    user = User(**data.model_dump())
    db.add(user)
    _commit(db)
    return user


def list_users(db: Session, *, limit: int, offset: int) -> Sequence[User]:
    query = select(User).order_by(User.id).limit(limit).offset(offset)
    return db.scalars(query).all()


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def update_user(db: Session, user: User, data: UserUpdate) -> User:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    _commit(db)
    return user


def delete_user(db: Session, user: User) -> None:
    db.delete(user)
    db.commit()
