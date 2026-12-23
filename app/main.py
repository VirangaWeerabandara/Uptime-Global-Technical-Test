from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.api import health
from app.api.v1 import api_router
from app.core.config import Settings, get_settings


async def internal_server_error(request: Request, exc: Exception) -> JSONResponse:
    # Starlette re-raises the error after this response is sent, so the server
    # still logs the traceback. The client gets JSON without internal details.
    return JSONResponse(
        {"detail": "Internal server error"},
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name)
    app.add_exception_handler(Exception, internal_server_error)
    app.include_router(health.router)
    app.include_router(api_router)
    return app


app = create_app()
