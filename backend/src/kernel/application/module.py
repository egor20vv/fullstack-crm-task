"""Bounded-context module contract.

The composition root calls ``IModule.load`` once. The module attaches
handlers, DI, inbound adapters and lifespan hooks through ``IModuleContext``.
Kernel does not import FastAPI or dishka: routers and providers are objects.
"""

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from kernel.application.cqrs import IHandler
from kernel.application.mediator import HandlerRegistry
from kernel.errors import Error


type LifespanHook = Callable[[Any], Awaitable[None]]


class IModuleContext(ABC):
    """API a module uses to attach itself to the process.

    Implemented by ``common`` and invoked from the composition root.
    """

    @abstractmethod
    def add_handlers(self, *handler_types: type[IHandler[Any, Any]]) -> None:
        """Register CQRS handlers of this module."""

    @abstractmethod
    def add_startup(self, hook: LifespanHook) -> None:
        """Run ``hook(runtime)`` before the process serves traffic."""

    @abstractmethod
    def add_shutdown(self, hook: LifespanHook) -> None:
        """Run ``hook(runtime)`` when the process stops."""

    @abstractmethod
    def add_provider(self, provider: object) -> None:
        """Register a DI provider of this module."""

    @abstractmethod
    def add_router(self, router: object) -> None:
        """Register an inbound adapter (HTTP router, consumer, ...)."""

    @abstractmethod
    def add_error_status(self, mapping: Mapping[Error, int]) -> None:
        """Declare transport status overrides for this module's errors."""


class IModule(ABC):
    """A bounded context that can attach itself to the process."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Stable module name."""

    @abstractmethod
    def load(self, ctx: IModuleContext) -> None:
        """Register everything this module needs. Called once by the root."""


def collect_handlers(
    handler_types: Sequence[type[IHandler[Any, Any]]],
) -> HandlerRegistry:
    """Build a registry from handler classes marked with ``@handles``."""
    registry = HandlerRegistry()
    for handler_type in handler_types:
        registry.register_handled(handler_type)
    return registry
