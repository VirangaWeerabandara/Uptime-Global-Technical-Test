from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Explicit names keep migrations deterministic and let the API recognise which
# constraint a database error came from.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


# Largest value of a PostgreSQL integer column. IDs above it would make the
# database raise an out-of-range error (500) instead of the API returning 422.
MAX_INTEGER_ID = 2**31 - 1


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
