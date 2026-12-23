"""Unit of work port."""

from abc import ABC, abstractmethod
from types import TracebackType
from typing import Self


class IUnitOfWork(ABC):
    """Transaction boundary for one use-case.

    Typical usage::

        async with uow:
            await repo.save(aggregate)
    """

    @abstractmethod
    async def commit(self) -> None:
        """Persist changes of the current transaction."""

    @abstractmethod
    async def rollback(self) -> None:
        """Undo changes of the current transaction."""

    async def __aenter__(self) -> Self:
        """Open the transaction."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Commit on success, rollback on error."""
        if exc_type is not None:
            await self.rollback()
            return
        try:
            await self.commit()
        except Exception:
            await self.rollback()
            raise
