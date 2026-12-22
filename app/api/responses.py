from typing import Any

from app.schemas.error import ErrorResponse


def error_response(description: str) -> dict[str, Any]:
    """OpenAPI entry for an error a route raises itself, which FastAPI cannot infer."""
    return {"model": ErrorResponse, "description": description}
