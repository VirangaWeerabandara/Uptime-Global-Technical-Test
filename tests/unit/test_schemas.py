import pytest
from pydantic import ValidationError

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
