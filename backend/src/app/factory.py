"""HTTP application factory of the composition root."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from dishka.integrations.fastapi import DishkaRoute, setup_dishka
from fastapi import FastAPI

from app.container import create_container
from app.http.health import router as health_router
from app.modules import default_modules
from app.settings import AppSettings
from common.http.exception_handlers import register_exception_handlers
from common.http.request_id import register_request_id
from common.modules import ModuleBundle, load_modules
from common.tasks import TaskManager
from kernel.application.module import IModule
from kernel.core.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Run module hooks, then release process resources."""
    container = app.state.dishka_container
    bundle: ModuleBundle = app.state.module_bundle
    for hook in bundle.startups:
        await hook(container)
    yield
    for hook in reversed(bundle.shutdowns):
        await hook(container)
    task_manager = await container.get(TaskManager)
    await task_manager.cancel_all()
    await container.close()


def create_app(
    settings: AppSettings | None = None,
    *,
    modules: Sequence[IModule] | None = None,
) -> FastAPI:
    """Load modules, then compose FastAPI, DI and HTTP."""
    settings = settings or AppSettings()
    bundle = load_modules(modules if modules is not None else default_modules())
    setup_logging(
        settings.log_level,
        json_output=settings.log_json or settings.environment == "prod",
    )

    app = FastAPI(
        title=settings.app_name,
        debug=settings.debug,
        lifespan=lifespan,
        route_class=DishkaRoute,
    )
    app.state.module_bundle = bundle
    register_request_id(app)
    app.include_router(health_router)
    for router in bundle.routers:
        app.include_router(router)
    register_exception_handlers(app, http_status=bundle.error_status)
    setup_dishka(create_container(settings, bundle), app)
    return app
