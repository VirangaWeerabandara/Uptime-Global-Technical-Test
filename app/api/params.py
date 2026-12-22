from typing import Annotated

from fastapi import Path, Query

# IDs are PostgreSQL integer columns; larger values would make the database
# raise an out-of-range error (500) instead of the API returning 422.
MAX_ID = 2**31 - 1
DEFAULT_LIMIT = 20
MAX_LIMIT = 100

ResourceId = Annotated[int, Path(ge=1, le=MAX_ID)]
Limit = Annotated[
    int, Query(ge=1, le=MAX_LIMIT, description="Maximum number of items to return.")
]
Offset = Annotated[int, Query(ge=0, le=MAX_ID, description="Number of items to skip.")]
