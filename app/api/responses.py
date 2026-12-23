from typing import Any

from app.schemas.error import ErrorResponse

# The type FastAPI expects for a route's `responses` argument.
type Responses = dict[int | str, dict[str, Any]]


def error_response(description: str) -> dict[str, Any]:
    """OpenAPI entry for an error a route raises itself, which FastAPI cannot infer."""
    return {"model": ErrorResponse, "description": description}
