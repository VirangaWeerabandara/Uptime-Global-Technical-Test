from typing import Annotated

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field

from app.db.base import MAX_INTEGER_ID
from app.models import TaskPriority, TaskStatus

DEFAULT_LIMIT = 20
MAX_LIMIT = 100

ResourceId = Annotated[int, Path(ge=1, le=MAX_INTEGER_ID)]


class PaginationParams(BaseModel):
    # A misspelt parameter would otherwise be ignored, silently widening results.
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(
        DEFAULT_LIMIT,
        ge=1,
        le=MAX_LIMIT,
        description="Maximum number of items to return.",
    )
    offset: int = Field(
        0, ge=0, le=MAX_INTEGER_ID, description="Number of items to skip."
    )


class TaskListParams(PaginationParams):
    status: TaskStatus | None = Field(None, description="Only this status.")
    priority: TaskPriority | None = Field(None, description="Only this priority.")
    assigned_user_id: int | None = Field(
        None,
        ge=1,
        le=MAX_INTEGER_ID,
        description="Only tasks assigned to this user.",
    )
