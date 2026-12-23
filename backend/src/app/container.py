"""Process-wide DI. Module providers come from ``IModule.load``."""

from collections.abc import Sequence
from typing import Any

from dishka import AsyncContainer, Provider, Scope, make_async_container, provide
from dishka.integrations.fastapi import FastapiProvider

from app.settings import AppSettings
from common.database import DatabaseProvider
from common.modules import ModuleBundle
from common.tasks import TaskManager
from kernel.application import IMediator, Mediator, collect_handlers
from kernel.application.cqrs import IHandler
from kernel.application.mediator import HandlerRegistry


class RootProvider(Provider):
    """Process services that do not belong to any aggregate."""

    scope = Scope.APP

    def __init__(
        self,
        settings: AppSettings,
        handlers: Sequence[type[IHandler[Any, Any]]],
    ) -> None:
        """Bind process settings and collected module handlers."""
        super().__init__()
        self._settings = settings
        self._handlers = handlers

    @provide
    def settings(self) -> AppSettings:
        """Expose process settings."""
        return self._settings

    @provide
    def task_manager(self) -> TaskManager:
        """Create a process task registry."""
        return TaskManager()

    @provide
    def handler_registry(self) -> HandlerRegistry:
        """Register every handler that modules attached."""
        return collect_handlers(self._handlers)


class RootRequestProvider(Provider):
    """Request-scoped process graph."""

    scope = Scope.REQUEST

    @provide
    def mediator(
        self,
        container: AsyncContainer,
        registry: HandlerRegistry,
    ) -> IMediator:
        """Create a mediator that resolves handlers from this container."""
        return Mediator(container.get, registry)


def create_container(settings: AppSettings, bundle: ModuleBundle) -> AsyncContainer:
    """Build the process container from the root and loaded modules."""
    return make_async_container(
        RootProvider(settings, bundle.handlers),
        RootRequestProvider(),
        DatabaseProvider(settings.database_url),
        *bundle.providers,
        FastapiProvider(),
    )
