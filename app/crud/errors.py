import psycopg
from sqlalchemy.exc import IntegrityError


def violates(
    error: IntegrityError, kind: type[psycopg.Error], constraint_name: str
) -> bool:
    """Whether the database rejected a write because of this specific constraint."""
    cause = error.orig
    return isinstance(cause, kind) and cause.diag.constraint_name == constraint_name
