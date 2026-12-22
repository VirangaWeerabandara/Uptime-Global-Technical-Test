import pytest

from app.core.config import Settings
from app.main import create_app


def test_settings_use_default_app_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_NAME", raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_name == "Task Management API"


def test_settings_read_app_name_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_NAME", "Custom Name")

    settings = Settings(_env_file=None)

    assert settings.app_name == "Custom Name"


def test_create_app_uses_settings_for_title() -> None:
    app = create_app(Settings(_env_file=None, app_name="From Settings"))

    assert app.title == "From Settings"
