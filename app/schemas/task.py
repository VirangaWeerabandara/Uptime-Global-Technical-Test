from datetime import UTC, date, datetime
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    Strict,
    StringConstraints,
)

from app.db.base import MAX_INTEGER_ID
from app.models.task import TITLE_MAX_LENGTH, TaskPriority, TaskStatus
from app.schemas.validators import NotNull

DESCRIPTION_MAX_LENGTH = 5000


def utc_today() -> date:
    return datetime.now(UTC).date()


def _require_date_string(value: Any) -> Any:
    # Without this, Pydantic reads a JSON number as a Unix timestamp.
    if not isinstance(value, str):
        raise ValueError("must be a date string in YYYY-MM-DD format")
    return value


def _not_in_the_past(value: date) -> date:
    if value < utc_today():
        raise ValueError("must be today or later (UTC)")
    return value


TaskTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX_LENGTH),
]
TaskDescription = Annotated[str, StringConstraints(max_length=DESCRIPTION_MAX_LENGTH)]
# Strict: reject true (which Pydantic would read as user 1) and numeric strings.
UserReference = Annotated[int, Strict(), Field(ge=1, le=MAX_INTEGER_ID)]
DueDate = Annotated[
    date, BeforeValidator(_require_date_string), AfterValidator(_not_in_the_past)
]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TaskTitle
    description: TaskDescription | None = None
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM
    assigned_user_id: UserReference | None = None
    due_date: DueDate | None = None


class TaskUpdate(BaseModel):
    """Every field is optional. Only description, assigned_user_id and due_date
    accept null, which clears them."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[TaskTitle | None, NotNull] = None
    description: TaskDescription | None = None
    status: Annotated[TaskStatus | None, NotNull] = None
    priority: Annotated[TaskPriority | None, NotNull] = None
    assigned_user_id: UserReference | None = None
    due_date: DueDate | None = None


class TaskAssignment(BaseModel):
    """Body of PUT /tasks/{id}/assignee. user_id is required; null unassigns."""

    model_config = ConfigDict(extra="forbid")

    user_id: UserReference | None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    assigned_user_id: int | None
    due_date: date | None
    created_at: datetime
    updated_at: datetime
