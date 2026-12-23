"""Storage port and recorded results for one isolated CRM scope."""

from abc import ABC, abstractmethod
from datetime import datetime
from itertools import combinations
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from modules.crm.application.input import FileInput
from modules.crm.domain.contacts import Contact
from modules.crm.domain.deal import Deal, ScopedId
from modules.crm.domain.decision import Candidate, Outcome, StageCatalog


class ProcessingResult(BaseModel):
    request_id: str | None
    outcome: Outcome
    reason: str
    incoming_id: int | None = None
    primary_id: int | None = None
    candidate_ids: tuple[int, ...] = ()
    evidence: dict[int, tuple[str, ...]] = Field(default_factory=dict)
    candidate_roles: dict[int, str] = Field(default_factory=dict)
    primary_reason: str | None = None
    conflicts: dict[str, list[Any]] = Field(default_factory=dict)
    review_id: UUID | None = None
    before: dict[int, Any] = Field(default_factory=dict)
    after: dict[int, Any] = Field(default_factory=dict)
    original_outcome: Outcome | None = None
    error_code: str | None = None


class ReviewCase(BaseModel):
    id: UUID
    incoming_id: int
    candidate_ids: tuple[int, ...]
    status: str = "OPEN"
    resolution: dict[str, Any] | None = None


class StoredRequest(BaseModel):
    body: dict[str, Any]
    result: ProcessingResult


class CrmStore(ABC):
    """Persistence contract for transactional use cases, bound to one run."""

    run_id: UUID

    @abstractmethod
    async def stage_catalog(self) -> StageCatalog:
        """Return configured stage semantics and priority."""

    @abstractmethod
    async def allocate(self, entity: str) -> ScopedId:
        """Reserve an identifier in this run."""
        ...

    @abstractmethod
    async def get_deal(self, deal_id: int) -> Deal | None:
        """Load a deal in this run."""
        ...

    @abstractmethod
    async def save_deal(self, deal: Deal) -> None:
        """Persist the deal in the current transaction."""
        ...

    @abstractmethod
    async def get_contact(self, contact_id: int) -> Contact | None:
        """Retrieve a contact in this run."""
        ...

    @abstractmethod
    async def save_contact(self, contact: Contact) -> None:
        """Persist a new contact and its communication channels."""
        ...

    @abstractmethod
    async def save_file(self, file: FileInput) -> None:
        """Import a file reference."""
        ...

    @abstractmethod
    async def file_exists(self, file_id: int) -> bool:
        """Check that a scoped file exists."""

    @abstractmethod
    async def get_file(self, file_id: int) -> FileInput | None:
        """Read file metadata without opening the document."""

    @abstractmethod
    async def historical_deals(self, deal_id: int) -> list[Deal]:
        """Read deals related to the current group by historical links."""
        ...

    @abstractmethod
    async def candidates(self, incoming: Deal) -> list[Candidate]:
        """Find candidate deals and their matching evidence."""
        ...

    @abstractmethod
    async def absorbed(self, primary_id: int) -> list[Deal]:
        """Find records directly linked to the given primary."""
        ...

    @abstractmethod
    async def lock_deals(self, deal_ids: list[int]) -> None:
        """Lock participants in deterministic order until transaction completion."""
        ...

    @abstractmethod
    async def get_request(self, request_id: str) -> StoredRequest | None:
        """Fetch an earlier delivery result."""
        ...

    @abstractmethod
    async def save_request(self, request_id: str, record: StoredRequest) -> None:
        """Record the result of a unique request."""
        ...

    @abstractmethod
    async def get_review(self, review_id: UUID) -> ReviewCase | None:
        """Load the review case."""
        ...

    @abstractmethod
    async def save_review(self, case: ReviewCase) -> None:
        """Persist a review case and its resolution."""
        ...

    @abstractmethod
    async def relate(self, left: int, right: int, kind: str) -> None:
        """Record a historical or negative relationship."""
        ...

    @abstractmethod
    async def are_distinct(self, left: int, right: int) -> bool:
        """Check prior distinct decisions against current roots."""
        ...

    async def any_distinct(self, deal_ids: list[int]) -> bool:
        """Check all group participants against saved negative relations."""
        for left, right in combinations(deal_ids, 2):
            if await self.are_distinct(left, right):
                return True
        return False

    async def distinct_pairs(self, deal_ids: list[int]) -> list[tuple[int, int]]:
        """Return previously distinguished pairs within the selected current roots."""
        return [
            (left, right)
            for left, right in combinations(sorted(set(deal_ids)), 2)
            if await self.are_distinct(left, right)
        ]

    @abstractmethod
    async def audit(self, event_type: str, payload: dict[str, Any]) -> None:
        """Store an immutable operation event."""
        ...

    @abstractmethod
    async def record_delivery(
        self,
        ordinal: int,
        scenario: str | None,
        body: dict[str, Any],
        result: ProcessingResult,
        started_at: datetime,
        finished_at: datetime,
    ) -> None:
        """Save an attempted delivery and update run progress."""
        ...
