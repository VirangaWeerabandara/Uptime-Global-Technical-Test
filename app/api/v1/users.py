from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import DbSession
from app.api.params import PaginationParams, ResourceId
from app.api.responses import Responses, error_response
from app.crud import users as crud
from app.models import User
from app.schemas.user import UserCreate, UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])

DUPLICATE_EMAIL_DETAIL = "A user with this email already exists"

USER_NOT_FOUND: Responses = {404: error_response("The user does not exist.")}
EMAIL_TAKEN: Responses = {409: error_response("Another user already has this email.")}


def user_not_found(user_id: int) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"User {user_id} not found")


def get_existing_user(user_id: ResourceId, db: DbSession) -> User:
    user = crud.get_user(db, user_id)
    if user is None:
        raise user_not_found(user_id)
    return user


ExistingUser = Annotated[User, Depends(get_existing_user)]


@router.post("", status_code=status.HTTP_201_CREATED, responses=EMAIL_TAKEN)
def create_user(data: UserCreate, db: DbSession) -> UserResponse:
    try:
        user = crud.create_user(db, data)
    except crud.EmailAlreadyExistsError:
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE_EMAIL_DETAIL) from None
    return UserResponse.model_validate(user)


@router.get("")
def list_users(
    db: DbSession, params: Annotated[PaginationParams, Query()]
) -> list[UserResponse]:
    users = crud.list_users(db, limit=params.limit, offset=params.offset)
    return [UserResponse.model_validate(user) for user in users]


@router.get("/{user_id}", responses=USER_NOT_FOUND)
def get_user(user: ExistingUser) -> UserResponse:
    return UserResponse.model_validate(user)


@router.patch("/{user_id}", responses={**USER_NOT_FOUND, **EMAIL_TAKEN})
def update_user(user: ExistingUser, data: UserUpdate, db: DbSession) -> UserResponse:
    try:
        user = crud.update_user(db, user, data)
    except crud.UserNotFoundError as error:
        raise user_not_found(error.user_id) from None
    except crud.EmailAlreadyExistsError:
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE_EMAIL_DETAIL) from None
    return UserResponse.model_validate(user)


@router.delete(
    "/{user_id}", status_code=status.HTTP_204_NO_CONTENT, responses=USER_NOT_FOUND
)
def delete_user(user_id: ResourceId, db: DbSession) -> None:
    try:
        crud.delete_user(db, user_id)
    except crud.UserNotFoundError:
        raise user_not_found(user_id) from None
