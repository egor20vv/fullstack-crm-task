"""Persistence contract for execution history."""

from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID

from modules.runs.domain.run import Run


class IRunRepository(ABC):
    """Read and persist the run lifecycle."""

    @abstractmethod
    async def initial_state(self) -> dict[str, Any]:
        """Read the immutable baseline used by new runs."""

    @abstractmethod
    async def get_by_id(self, run_id: UUID) -> Run | None:
        """Retrieve an existing isolated execution."""

    @abstractmethod
    async def save(self, run: Run) -> None:
        """Persist a run without committing the transaction."""

    @abstractmethod
    async def items(
        self, run_id: UUID, limit: int, after_ordinal: int | None
    ) -> list[dict[str, Any]]:
        """List deliveries recorded for the run."""

    @abstractmethod
    async def list_runs(self, limit: int, before: UUID | None) -> list[Run]:
        """List historical runs."""
