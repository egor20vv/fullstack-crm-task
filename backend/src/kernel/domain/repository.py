"""Persistence ports for aggregates."""

from abc import ABC, abstractmethod
from typing import Any

from kernel.domain.dtos import DomainDTO
from kernel.domain.entity import AggregateRoot
from kernel.domain.value_objects import ValueObject


class IFilter(DomainDTO):
    """Marker for a query filter.

    Declare optional fields on a subclass. Infrastructure maps them to SQL,
    Redis or another store. Do not put query logic here.
    """


class IRepository[TId: ValueObject, TEntity: AggregateRoot[Any], TFilter: IFilter](ABC):
    """Persistence port for one aggregate type.

    Commit and rollback belong to ``IUnitOfWork``, not to the repository.
    """

    @abstractmethod
    async def get_by_id(self, entity_id: TId) -> TEntity | None:
        """Load an aggregate by identity."""

    @abstractmethod
    async def find(self, entity_filter: TFilter) -> list[TEntity]:
        """Load aggregates matching ``entity_filter``."""

    @abstractmethod
    async def find_one(self, entity_filter: TFilter) -> TEntity | None:
        """Load a single aggregate matching ``entity_filter``.

        Raise a domain or infrastructure exception if the filter is ambiguous.
        """

    @abstractmethod
    async def save(self, entity: TEntity) -> None:
        """Insert or update an aggregate in the current unit of work."""

    @abstractmethod
    async def delete(self, entity: TEntity) -> None:
        """Delete an aggregate in the current unit of work."""
