from typing import Annotated

from fastapi import Path, Query

from app.db.base import MAX_INTEGER_ID

DEFAULT_LIMIT = 20
MAX_LIMIT = 100

ResourceId = Annotated[int, Path(ge=1, le=MAX_INTEGER_ID)]
Limit = Annotated[
    int, Query(ge=1, le=MAX_LIMIT, description="Maximum number of items to return.")
]
Offset = Annotated[
    int, Query(ge=0, le=MAX_INTEGER_ID, description="Number of items to skip.")
]
