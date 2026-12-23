import pytest
from fastapi.testclient import TestClient

from app.main import create_app

ERROR_SCHEMA = {"$ref": "#/components/schemas/ErrorResponse"}

# Every status code each operation can return. FastAPI only infers the success
# code and 422; routes declare their own 404 and 409.
EXPECTED_STATUS_CODES = {
    ("get", "/health"): {"200"},
    ("post", "/api/v1/users"): {"201", "409", "422"},
    ("get", "/api/v1/users"): {"200", "422"},
    ("get", "/api/v1/users/{user_id}"): {"200", "404", "422"},
    ("patch", "/api/v1/users/{user_id}"): {"200", "404", "409", "422"},
    ("delete", "/api/v1/users/{user_id}"): {"204", "404", "422"},
    ("post", "/api/v1/tasks"): {"201", "404", "422"},
    ("get", "/api/v1/tasks"): {"200", "422"},
    ("get", "/api/v1/tasks/{task_id}"): {"200", "404", "422"},
    ("patch", "/api/v1/tasks/{task_id}"): {"200", "404", "422"},
    ("delete", "/api/v1/tasks/{task_id}"): {"204", "404", "422"},
    ("put", "/api/v1/tasks/{task_id}/assignee"): {"200", "404", "422"},
}


@pytest.fixture(scope="module")
def openapi() -> dict[str, object]:
    # Building the schema needs no database.
    response = TestClient(create_app()).get("/openapi.json")
    assert response.status_code == 200
    return response.json()


def operations(openapi: dict[str, object]) -> dict[tuple[str, str], dict]:
    return {
        (method, path): operation
        for path, methods in openapi["paths"].items()
        for method, operation in methods.items()
    }


def test_every_operation_documents_the_status_codes_it_returns(
    openapi: dict[str, object],
) -> None:
    documented = {
        key: set(operation["responses"])
        for key, operation in operations(openapi).items()
    }

    assert documented == EXPECTED_STATUS_CODES


def test_documented_errors_describe_the_error_body(openapi: dict[str, object]) -> None:
    for key, operation in operations(openapi).items():
        for code in {"404", "409"} & set(operation["responses"]):
            response = operation["responses"][code]
            assert response["content"]["application/json"]["schema"] == ERROR_SCHEMA, (
                key,
                code,
            )
            assert response["description"], (key, code)

    assert openapi["components"]["schemas"]["ErrorResponse"] == {
        "properties": {"detail": {"type": "string", "title": "Detail"}},
        "type": "object",
        "required": ["detail"],
        "title": "ErrorResponse",
    }


def test_list_endpoints_document_their_query_parameters(
    openapi: dict[str, object],
) -> None:
    paths = openapi["paths"]

    def names(path: str) -> list[str]:
        return [parameter["name"] for parameter in paths[path]["get"]["parameters"]]

    assert names("/api/v1/users") == ["limit", "offset"]
    assert names("/api/v1/tasks") == [
        "limit",
        "offset",
        "status",
        "priority",
        "assigned_user_id",
    ]
