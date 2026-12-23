"""Transactional in-memory test adapter; production uses SqlCrmStore."""

from copy import deepcopy
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from kernel.domain import IUnitOfWork
from modules.crm.application.input import FileInput
from modules.crm.application.store import (
    CrmStore,
    ProcessingResult,
    ReviewCase,
    StoredRequest,
)
from modules.crm.domain.contacts import Contact
from modules.crm.domain.deal import Deal, ScopedId
from modules.crm.domain.decision import DEFAULT_STAGES, Candidate, StageCatalog


class MemoryStore(CrmStore, IUnitOfWork):
    def __init__(self) -> None:
        self.run_id = uuid4()
        self.deals: dict[int, Deal] = {}
        self.contacts: dict[int, Contact] = {}
        self.files: dict[int, FileInput] = {}
        self.requests: dict[str, StoredRequest] = {}
        self.reviews: dict[UUID, ReviewCase] = {}
        self.relations: set[tuple[int, int, str]] = set()
        self.events: list[dict[str, Any]] = []
        self.deliveries: list[ProcessingResult] = []
        self.counters: dict[str, int] = {}
        self._backup: dict[str, Any] = {}
        self.stages = DEFAULT_STAGES.copy()

    async def stage_catalog(self) -> StageCatalog:
        return self.stages.copy()

    async def __aenter__(self) -> "MemoryStore":
        self._backup = deepcopy({k: v for k, v in vars(self).items() if k != "_backup"})
        return self

    async def commit(self) -> None:
        self._backup = {}

    async def rollback(self) -> None:
        vars(self).update(self._backup)
        self._backup = {}

    async def allocate(self, entity: str) -> ScopedId:
        rows = self.deals if entity == "deals" else self.contacts
        self.counters[entity] = (
            max(max(rows, default=0), self.counters.get(entity, 0)) + 1
        )
        return ScopedId(run_id=self.run_id, value=self.counters[entity])

    async def get_deal(self, deal_id: int) -> Deal | None:
        return deepcopy(self.deals.get(deal_id))

    async def save_deal(self, deal: Deal) -> None:
        self.deals[deal.uid.value] = deepcopy(deal)

    async def get_contact(self, contact_id: int) -> Contact | None:
        return deepcopy(self.contacts.get(contact_id))

    async def save_contact(self, contact: Contact) -> None:
        self.contacts[contact.uid.value] = deepcopy(contact)

    async def save_file(self, file: FileInput) -> None:
        self.files[file.id] = file

    async def file_exists(self, file_id: int) -> bool:
        return file_id in self.files

    async def get_file(self, file_id: int) -> FileInput | None:
        return self.files.get(file_id)

    async def historical_deals(self, deal_id: int) -> list[Deal]:
        members = {
            deal.uid.value
            for deal in self.deals.values()
            if deal.uid.value == deal_id or deal.merged_into_id == deal_id
        }
        related = {
            value
            for left, right, kind in self.relations
            if kind == "historical" and (left in members or right in members)
            for value in (left, right)
        }
        return [deepcopy(self.deals[value]) for value in sorted(related - members)]

    def _keys(self, deal: Deal) -> set[tuple[str, str]]:
        result = {("contact_id", str(link.contact_id)) for link in deal.contacts}
        result.update(
            (channel.kind, f"{channel.provider or ''}:{channel.normalized}")
            for link in deal.contacts
            for channel in self.contacts[link.contact_id].communications
            if channel.normalized is not None
        )
        result.update(
            ("payment", f"{ref.kind}:{ref.namespace}:{ref.external_id}")
            for ref in deal.payments
        )
        return result

    async def candidates(self, incoming: Deal) -> list[Candidate]:
        keys = self._keys(incoming)
        found: dict[int, set[str]] = {}
        for deal in self.deals.values():
            overlap = keys & self._keys(deal)
            if overlap:
                root = deal.merged_into_id or deal.uid.value
                found.setdefault(root, set()).update(
                    f"{kind}:{value}" for kind, value in overlap
                )
        return [
            Candidate(
                deepcopy(self.deals[root]),
                tuple(sorted(evidence)),
                any(
                    case.status == "OPEN" and case.incoming_id == root
                    for case in self.reviews.values()
                ),
                all(item.startswith("IM:") for item in evidence),
            )
            for root, evidence in sorted(found.items())
            if root != incoming.uid.value
            and not await self.are_distinct(incoming.uid.value, root)
        ]

    async def absorbed(self, primary_id: int) -> list[Deal]:
        return [
            deepcopy(deal)
            for deal in self.deals.values()
            if deal.merged_into_id == primary_id
        ]

    async def lock_deals(self, deal_ids: list[int]) -> None:
        pass

    async def get_request(self, request_id: str) -> StoredRequest | None:
        return deepcopy(self.requests.get(request_id))

    async def save_request(self, request_id: str, record: StoredRequest) -> None:
        self.requests[request_id] = deepcopy(record)

    async def get_review(self, review_id: UUID) -> ReviewCase | None:
        return deepcopy(self.reviews.get(review_id))

    async def save_review(self, case: ReviewCase) -> None:
        self.reviews[case.id] = deepcopy(case)

    async def relate(self, left: int, right: int, kind: str) -> None:
        low, high = sorted((left, right))
        self.relations.add((low, high, kind))

    async def are_distinct(self, left: int, right: int) -> bool:
        def root(deal_id: int) -> int:
            deal = self.deals.get(deal_id)
            return deal.merged_into_id if deal and deal.merged_into_id else deal_id

        return any(
            kind == "distinct" and {root(a), root(b)} == {root(left), root(right)}
            for a, b, kind in self.relations
        )

    async def audit(self, event_type: str, payload: dict[str, Any]) -> None:
        self.events.append({"type": event_type, "payload": deepcopy(payload)})

    async def record_delivery(
        self,
        ordinal: int,
        scenario: str | None,
        body: dict[str, Any],
        result: ProcessingResult,
        started_at: datetime,
        finished_at: datetime,
    ) -> None:
        self.deliveries.append(deepcopy(result))
