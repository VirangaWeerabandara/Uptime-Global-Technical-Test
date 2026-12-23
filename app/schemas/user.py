from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, StringConstraints

from app.models.user import NAME_MAX_LENGTH
from app.schemas.validators import NotNull


def _lowercase_email(value: str) -> str:
    # EmailStr lowercases only the domain; storage rules need the whole address.
    return value.lower()


UserName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_MAX_LENGTH),
]
UserEmail = Annotated[EmailStr, AfterValidator(_lowercase_email)]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: UserName
    email: UserEmail


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[UserName | None, NotNull] = None
    email: Annotated[UserEmail | None, NotNull] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    created_at: datetime
