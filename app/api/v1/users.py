from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import DbSession
from app.api.params import DEFAULT_LIMIT, Limit, Offset, ResourceId
from app.crud import users as crud
from app.models import User
from app.schemas.user import UserCreate, UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])

DUPLICATE_EMAIL_DETAIL = "A user with this email already exists"


def get_existing_user(user_id: ResourceId, db: DbSession) -> User:
    user = crud.get_user(db, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"User {user_id} not found")
    return user


ExistingUser = Annotated[User, Depends(get_existing_user)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, db: DbSession) -> UserResponse:
    try:
        user = crud.create_user(db, data)
    except crud.EmailAlreadyExistsError:
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE_EMAIL_DETAIL) from None
    return UserResponse.model_validate(user)


@router.get("")
def list_users(
    db: DbSession, limit: Limit = DEFAULT_LIMIT, offset: Offset = 0
) -> list[UserResponse]:
    users = crud.list_users(db, limit=limit, offset=offset)
    return [UserResponse.model_validate(user) for user in users]


@router.get("/{user_id}")
def get_user(user: ExistingUser) -> UserResponse:
    return UserResponse.model_validate(user)


@router.patch("/{user_id}")
def update_user(user: ExistingUser, data: UserUpdate, db: DbSession) -> UserResponse:
    try:
        user = crud.update_user(db, user, data)
    except crud.EmailAlreadyExistsError:
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE_EMAIL_DETAIL) from None
    return UserResponse.model_validate(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user: ExistingUser, db: DbSession) -> None:
    crud.delete_user(db, user)
