"""DDD tactical types."""

from kernel.domain.dtos import DomainDTO
from kernel.domain.entity import AggregateRoot, Entity
from kernel.domain.events import DomainEvent
from kernel.domain.exception import DomainException
from kernel.domain.repository import IFilter, IRepository
from kernel.domain.rule import BusinessRule
from kernel.domain.uow import IUnitOfWork
from kernel.domain.value_objects import DateTime, IdentityUUID, TimeDelta, ValueObject
from kernel.errors import Error, Errors


__all__ = [
    "AggregateRoot",
    "BusinessRule",
    "DateTime",
    "DomainDTO",
    "DomainEvent",
    "DomainException",
    "Entity",
    "Error",
    "Errors",
    "IFilter",
    "IRepository",
    "IUnitOfWork",
    "IdentityUUID",
    "TimeDelta",
    "ValueObject",
]
