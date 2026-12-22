from fastapi import FastAPI

from app.api import health
from app.api.v1 import api_router
from app.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name)
    app.include_router(health.router)
    app.include_router(api_router)
    return app


app = create_app()
