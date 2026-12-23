"""Persistence contract for CRM deals."""

from abc import ABC, abstractmethod
from uuid import UUID

from modules.crm.domain.deal import Deal, ScopedId
from modules.crm.domain.decision import StageCatalog


class IDealRepository(ABC):
    """Read and persist deals within the current unit of work."""

    @abstractmethod
    async def stage_catalog(self) -> StageCatalog:
        """Read the configured stage definitions."""

    @abstractmethod
    async def get_by_id(self, uid: ScopedId) -> Deal | None:
        """Look up the original numeric ID within its run."""

    @abstractmethod
    async def save(self, deal: Deal) -> None:
        """Persist the deal and its contact links without committing."""

    @abstractmethod
    async def allocate_id(self, run_id: UUID) -> ScopedId:
        """Reserve the next numeric deal ID after importing original IDs."""
