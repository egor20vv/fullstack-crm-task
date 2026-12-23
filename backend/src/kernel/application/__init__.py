"""Application organization: CQRS, mediator, ports."""

from kernel.application.cqrs import Command, Event, IHandler, Query
from kernel.application.dtos import ApplicationDTO
from kernel.application.exception import ApplicationException, InfrastructureException
from kernel.application.mediator import HandlerRegistry, IMediator, Mediator, handles
from kernel.application.module import (
    IModule,
    IModuleContext,
    LifespanHook,
    collect_handlers,
)
from kernel.application.ports import IKeyValueStore
from kernel.errors import GeneralErrors


__all__ = [
    "ApplicationDTO",
    "ApplicationException",
    "Command",
    "Event",
    "GeneralErrors",
    "HandlerRegistry",
    "IHandler",
    "IKeyValueStore",
    "IMediator",
    "IModule",
    "IModuleContext",
    "InfrastructureException",
    "LifespanHook",
    "Mediator",
    "Query",
    "collect_handlers",
    "handles",
]
