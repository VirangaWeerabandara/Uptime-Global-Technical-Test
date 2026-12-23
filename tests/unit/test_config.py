import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app

DATABASE_URL = "postgresql+psycopg://user:password@localhost:5432/example"


def test_settings_use_default_app_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_NAME", raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)

    settings = Settings(_env_file=None)

    assert settings.app_name == "Task Management API"


def test_settings_read_values_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_NAME", "Custom Name")
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)

    settings = Settings(_env_file=None)

    assert settings.app_name == "Custom Name"
    assert settings.database_url.get_secret_value() == DATABASE_URL


def test_settings_hide_the_database_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)

    settings = Settings(_env_file=None)

    assert "password" not in repr(settings)
    assert "password" not in str(settings.database_url)
    assert "password" not in settings.model_dump_json()


def test_settings_require_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


def test_create_app_uses_settings_for_title() -> None:
    settings = Settings(
        _env_file=None, app_name="From Settings", database_url=DATABASE_URL
    )

    app = create_app(settings)

    assert app.title == "From Settings"
