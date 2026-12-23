from typing import Any

from pydantic import BeforeValidator


def _reject_null(value: Any) -> Any:
    if value is None:
        raise ValueError("must not be null")
    return value


# For optional PATCH fields whose column is NOT NULL: an omitted field keeps
# its default and is never validated, so only an explicit JSON null is rejected.
NotNull = BeforeValidator(_reject_null)
