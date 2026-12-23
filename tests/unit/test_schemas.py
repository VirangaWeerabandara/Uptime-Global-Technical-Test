from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from app.models import TaskPriority, TaskStatus
from app.schemas.task import TaskAssignment, TaskCreate, TaskUpdate, utc_today
from app.schemas.user import UserCreate, UserUpdate


def error_types(exc_info: pytest.ExceptionInfo[ValidationError]) -> list[str]:
    return [error["type"] for error in exc_info.value.errors()]


class TestUserCreate:
    def test_trims_name(self) -> None:
        user = UserCreate(name="  Ada Lovelace \n", email="ada@example.com")

        assert user.name == "Ada Lovelace"

    def test_lowercases_the_whole_email(self) -> None:
        user = UserCreate(name="Ada", email="Ada.Lovelace@Example.COM")

        assert user.email == "ada.lovelace@example.com"

    @pytest.mark.parametrize("name", ["", "   ", "\t"])
    def test_rejects_blank_name(self, name: str) -> None:
        with pytest.raises(ValidationError) as exc_info:
            UserCreate(name=name, email="ada@example.com")

        assert error_types(exc_info) == ["string_too_short"]

    def test_rejects_name_longer_than_100_characters(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            UserCreate(name="a" * 101, email="ada@example.com")

        assert error_types(exc_info) == ["string_too_long"]

    def test_accepts_name_of_100_characters_after_trimming(self) -> None:
        user = UserCreate(name=f"  {'a' * 100}  ", email="ada@example.com")

        assert user.name == "a" * 100

    @pytest.mark.parametrize("email", ["not-an-email", "ada@", "@example.com"])
    def test_rejects_invalid_email(self, email: str) -> None:
        with pytest.raises(ValidationError) as exc_info:
            UserCreate(name="Ada", email=email)

        assert error_types(exc_info) == ["value_error"]

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            UserCreate.model_validate(
                {"name": "Ada", "email": "ada@example.com", "id": 1}
            )

        assert error_types(exc_info) == ["extra_forbidden"]


class TestUserUpdate:
    def test_omitted_fields_are_not_set(self) -> None:
        update = UserUpdate.model_validate({"name": "Ada"})

        assert update.model_dump(exclude_unset=True) == {"name": "Ada"}

    def test_empty_body_sets_nothing(self) -> None:
        assert UserUpdate.model_validate({}).model_dump(exclude_unset=True) == {}

    @pytest.mark.parametrize("field", ["name", "email"])
    def test_rejects_explicit_null(self, field: str) -> None:
        with pytest.raises(ValidationError) as exc_info:
            UserUpdate.model_validate({field: None})

        errors = exc_info.value.errors()
        assert [error["loc"] for error in errors] == [(field,)]
        assert "must not be null" in errors[0]["msg"]

    def test_applies_the_same_rules_as_create(self) -> None:
        update = UserUpdate.model_validate(
            {"name": "  Ada  ", "email": "ADA@Example.com"}
        )

        assert update.model_dump(exclude_unset=True) == {
            "name": "Ada",
            "email": "ada@example.com",
        }

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            UserUpdate.model_validate({"created_at": "2020-01-01T00:00:00Z"})

        assert error_types(exc_info) == ["extra_forbidden"]


class TestTaskCreate:
    def test_applies_defaults(self) -> None:
        task = TaskCreate.model_validate({"title": "Write report"})

        assert task.model_dump() == {
            "title": "Write report",
            "description": None,
            "status": TaskStatus.PENDING,
            "priority": TaskPriority.MEDIUM,
            "assigned_user_id": None,
            "due_date": None,
        }

    def test_trims_title(self) -> None:
        assert TaskCreate(title="  Write report  ").title == "Write report"

    @pytest.mark.parametrize("title", ["", "   "])
    def test_rejects_blank_title(self, title: str) -> None:
        with pytest.raises(ValidationError) as exc_info:
            TaskCreate(title=title)

        assert error_types(exc_info) == ["string_too_short"]

    def test_accepts_due_date_of_today(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.schemas.task.utc_today", lambda: date(2030, 6, 15))

        task = TaskCreate.model_validate({"title": "x", "due_date": "2030-06-15"})

        assert task.due_date == date(2030, 6, 15)

    def test_rejects_due_date_before_today(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("app.schemas.task.utc_today", lambda: date(2030, 6, 15))

        with pytest.raises(ValidationError) as exc_info:
            TaskCreate.model_validate({"title": "x", "due_date": "2030-06-14"})

        assert "must be today or later (UTC)" in str(exc_info.value)

    def test_rejects_a_number_as_due_date(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            TaskCreate.model_validate({"title": "x", "due_date": 1893456000})

        assert "YYYY-MM-DD" in str(exc_info.value)

    @pytest.mark.parametrize("user_id", [True, "1", 1.0, 0])
    def test_rejects_non_integer_or_non_positive_user_id(self, user_id: object) -> None:
        with pytest.raises(ValidationError):
            TaskCreate.model_validate({"title": "x", "assigned_user_id": user_id})

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            TaskCreate.model_validate({"title": "x", "updated_at": "2020-01-01"})

        assert error_types(exc_info) == ["extra_forbidden"]


class TestTaskUpdate:
    def test_omitted_fields_are_not_set(self) -> None:
        update = TaskUpdate.model_validate({"priority": "HIGH"})

        assert update.model_dump(exclude_unset=True) == {"priority": TaskPriority.HIGH}

    @pytest.mark.parametrize("field", ["title", "status", "priority"])
    def test_rejects_null_for_required_columns(self, field: str) -> None:
        with pytest.raises(ValidationError) as exc_info:
            TaskUpdate.model_validate({field: None})

        assert "must not be null" in str(exc_info.value)

    def test_accepts_null_for_nullable_columns(self) -> None:
        update = TaskUpdate.model_validate(
            {"description": None, "assigned_user_id": None, "due_date": None}
        )

        assert update.model_dump(exclude_unset=True) == {
            "description": None,
            "assigned_user_id": None,
            "due_date": None,
        }

    def test_rejects_a_past_due_date(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.schemas.task.utc_today", lambda: date(2030, 6, 15))

        with pytest.raises(ValidationError):
            TaskUpdate.model_validate({"due_date": "2030-06-14"})


class TestTaskAssignment:
    def test_accepts_a_user_id(self) -> None:
        assert TaskAssignment.model_validate({"user_id": 3}).user_id == 3

    def test_accepts_null_to_unassign(self) -> None:
        assert TaskAssignment.model_validate({"user_id": None}).user_id is None

    def test_requires_user_id(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            TaskAssignment.model_validate({})

        assert error_types(exc_info) == ["missing"]

    @pytest.mark.parametrize("user_id", [True, "3", 3.0, 0])
    def test_rejects_non_integer_or_non_positive_user_id(self, user_id: object) -> None:
        with pytest.raises(ValidationError):
            TaskAssignment.model_validate({"user_id": user_id})

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            TaskAssignment.model_validate({"user_id": 3, "assigned_user_id": 3})

        assert error_types(exc_info) == ["extra_forbidden"]


def test_utc_today_uses_utc_not_local_time() -> None:
    assert utc_today() == datetime.now(UTC).date()
