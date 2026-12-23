"""Collect module contributions for the composition root."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from dishka import Provider
from fastapi import APIRouter

from kernel.application.cqrs import IHandler
from kernel.application.module import IModule, IModuleContext, LifespanHook
from kernel.errors import Error


@dataclass
class ModuleBundle:
    """Everything modules attached while ``load`` ran."""

    handlers: list[type[IHandler[Any, Any]]] = field(default_factory=list)
    providers: list[Provider] = field(default_factory=list)
    routers: list[APIRouter] = field(default_factory=list)
    error_status: dict[Error, int] = field(default_factory=dict)
    startups: list[LifespanHook] = field(default_factory=list)
    shutdowns: list[LifespanHook] = field(default_factory=list)


class ModuleContext(IModuleContext):
    """Root-side collector used while a module loads."""

    def __init__(self, bundle: ModuleBundle) -> None:
        """Bind to the accumulating bundle."""
        self._bundle = bundle

    def add_handlers(self, *handler_types: type[IHandler[Any, Any]]) -> None:
        """Append CQRS handlers."""
        self._bundle.handlers.extend(handler_types)

    def add_startup(self, hook: LifespanHook) -> None:
        """Append a startup hook."""
        self._bundle.startups.append(hook)

    def add_shutdown(self, hook: LifespanHook) -> None:
        """Append a shutdown hook."""
        self._bundle.shutdowns.append(hook)

    def add_provider(self, provider: object) -> None:
        """Append a dishka provider."""
        if not isinstance(provider, Provider):
            raise TypeError(f"Expected dishka Provider, got {type(provider).__name__}")
        self._bundle.providers.append(provider)

    def add_router(self, router: object) -> None:
        """Append a FastAPI router."""
        if not isinstance(router, APIRouter):
            raise TypeError(f"Expected APIRouter, got {type(router).__name__}")
        self._bundle.routers.append(router)

    def add_error_status(self, mapping: Mapping[Error, int]) -> None:
        """Merge transport status overrides."""
        self._bundle.error_status.update(mapping)


def load_modules(modules: Sequence[IModule]) -> ModuleBundle:
    """Ask every module to attach itself. This is the only root-side call."""
    bundle = ModuleBundle()
    ctx = ModuleContext(bundle)
    for module in modules:
        module.load(ctx)
    return bundle
