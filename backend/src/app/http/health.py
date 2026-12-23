"""Liveness probe of the process. Not a use-case and not a module."""

from dishka.integrations.fastapi import FromDishka

from app.settings import AppSettings
from common.http.router import create_router


router = create_router(tags=["health"])


@router.get("/health")
async def get_health(settings: FromDishka[AppSettings]) -> dict[str, str]:
    """Return that this process can answer HTTP."""
    return {
        "name": settings.app_name,
        "status": "ok",
        "environment": settings.environment,
    }
