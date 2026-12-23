import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app


class UnexpectedError(Exception):
    pass


@pytest.fixture
def failing_app() -> FastAPI:
    """The real app plus one route that fails with an error nothing handles."""
    app = create_app()

    @app.get("/fail")
    def fail() -> None:
        raise UnexpectedError("details that must not reach the client")

    return app


def test_unexpected_error_returns_json_500(failing_app: FastAPI) -> None:
    client = TestClient(failing_app, raise_server_exceptions=False)

    response = client.get("/fail")

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"detail": "Internal server error"}


def test_unexpected_error_still_reaches_the_server(failing_app: FastAPI) -> None:
    # The error is re-raised after the response, so the server logs its
    # traceback; the JSON handler must not swallow it.
    client = TestClient(failing_app)

    with pytest.raises(UnexpectedError):
        client.get("/fail")
