"""FastAPI router that injects dishka dependencies."""

from typing import Any

from dishka.integrations.fastapi import DishkaRoute
from fastapi import APIRouter


def create_router(**kwargs: Any) -> APIRouter:
    """Create a router whose endpoints resolve ``FromDishka`` dependencies."""
    kwargs.setdefault("route_class", DishkaRoute)
    return APIRouter(**kwargs)
