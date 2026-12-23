"""PostgreSQL implementation of the scoped processing store."""

from collections import defaultdict
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Select,
    and_,
    any_,
    bindparam,
    func,
    insert,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from modules.crm.application.input import FileInput
from modules.crm.application.store import (
    CrmStore,
    ProcessingResult,
    ReviewCase,
    StoredRequest,
)
from modules.crm.domain.contacts import Communication, Contact
from modules.crm.domain.deal import Deal, ScopedId
from modules.crm.domain.decision import Candidate, StageCatalog
from modules.crm.infrastructure.repository import SqlDealRepository
from modules.crm.infrastructure.tables import (
    communications,
    contacts,
    deal_contacts,
    deal_payment_refs,
    deal_relations,
    deals,
    entity_counters,
    files,
    review_cases,
)
from modules.runs.infrastructure.tables import audit_events, requests, run_items, runs


class SqlCrmStore(CrmStore):
    def __init__(self, session: AsyncSession, run_id: UUID) -> None:
        self.session = session
        self.run_id = run_id
        self.deals = SqlDealRepository(session)

    async def stage_catalog(self) -> StageCatalog:
        """Fetch current stage definitions."""
        return await self.deals.stage_catalog()

    async def allocate(self, entity: str) -> ScopedId:
        """Reserve an identifier in this run."""
        if entity == "deals":
            return await self.deals.allocate_id(self.run_id)
        table = {
            "contacts": contacts,
            "communications": communications,
        }[entity]
        maximum = (
            select(func.coalesce(func.max(table.c.id), 0) + 1)
            .where(table.c.run_id == self.run_id)
            .scalar_subquery()
        )
        statement = pg_insert(entity_counters).values(
            run_id=self.run_id, entity=entity, last_id=maximum
        )
        statement_returning = statement.on_conflict_do_update(
            index_elements=[entity_counters.c.run_id, entity_counters.c.entity],
            set_={
                "last_id": func.greatest(
                    entity_counters.c.last_id + 1, statement.excluded.last_id
                )
            },
        ).returning(entity_counters.c.last_id)
        return ScopedId(
            run_id=self.run_id,
            value=(await self.session.execute(statement_returning)).scalar_one(),
        )

    async def get_deal(self, deal_id: int) -> Deal | None:
        """Load a deal in this run."""
        return await self.deals.get_by_id(ScopedId(run_id=self.run_id, value=deal_id))

    async def save_deal(self, deal: Deal) -> None:
        """Persist the deal in the current transaction."""
        if deal.uid.run_id != self.run_id:
            raise ValueError("Wrong run scope")
        await self.deals.save(deal)

    async def get_contact(self, contact_id: int) -> Contact | None:
        """Retrieve a contact in this run."""
        row = (
            (
                await self.session.execute(
                    select(contacts).where(
                        contacts.c.run_id == self.run_id, contacts.c.id == contact_id
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        data = dict(row)
        data.pop("run_id")
        data.pop("id")
        channels = await self.session.execute(
            select(communications).where(
                communications.c.run_id == self.run_id,
                communications.c.contact_id == contact_id,
            )
        )
        data["uid"] = ScopedId(run_id=self.run_id, value=contact_id)
        data["communications"] = tuple(
            Communication(
                kind=channel.type,
                value_type=channel.value_type,
                value=channel.value,
                provider=channel.provider,
            )
            for channel in channels
        )
        return Contact.model_validate(data)

    async def save_contact(self, contact: Contact) -> None:
        """Persist a new contact and its communication channels."""
        if contact.uid.run_id != self.run_id:
            raise ValueError("Wrong run scope")
        data = contact.model_dump(exclude={"uid", "communications"})
        await self.session.execute(
            insert(contacts).values(run_id=self.run_id, id=contact.uid.value, **data)
        )
        for channel in contact.communications:
            uid = await self.allocate("communications")
            await self.session.execute(
                insert(communications).values(
                    run_id=self.run_id,
                    id=uid.value,
                    contact_id=contact.uid.value,
                    type=channel.kind,
                    value_type=channel.value_type,
                    value=channel.value,
                    normalized_value=channel.normalized,
                    provider=channel.provider,
                    normalization_version=1,
                )
            )

    async def save_file(self, file: FileInput) -> None:
        """Import a file reference."""
        await self.session.execute(
            insert(files).values(run_id=self.run_id, **file.model_dump())
        )

    async def file_exists(self, file_id: int) -> bool:
        """Check that a scoped file exists."""
        return (
            await self.session.execute(
                select(files.c.id).where(
                    files.c.run_id == self.run_id, files.c.id == file_id
                )
            )
        ).scalar_one_or_none() is not None

    async def get_file(self, file_id: int) -> FileInput | None:
        """Return scoped metadata for the referenced file."""
        row = (
            (
                await self.session.execute(
                    select(files).where(
                        files.c.run_id == self.run_id, files.c.id == file_id
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        return FileInput.model_validate(
            {key: value for key, value in row.items() if key != "run_id"}
        )

    async def historical_deals(self, deal_id: int) -> list[Deal]:
        """Find historical relations of the current primary and its absorbed records."""
        members = select(deals.c.id).where(
            deals.c.run_id == self.run_id,
            or_(deals.c.id == deal_id, deals.c.merged_into_id == deal_id),
        )
        links = await self.session.execute(
            select(deal_relations.c.left_deal_id, deal_relations.c.right_deal_id).where(
                deal_relations.c.run_id == self.run_id,
                deal_relations.c.kind == "historical",
                or_(
                    deal_relations.c.left_deal_id.in_(members),
                    deal_relations.c.right_deal_id.in_(members),
                ),
            )
        )
        related = {
            value for row in links for value in (row.left_deal_id, row.right_deal_id)
        }
        excluded: set[int] = set(
            (
                await self.session.execute(members.where(deals.c.id.in_(related)))
            ).scalars()
        )
        return list(
            (await self.deals.get_many(self.run_id, related - excluded)).values()
        )

    async def candidates(self, incoming: Deal) -> list[Candidate]:
        """Find candidate deals and their matching evidence."""
        ids = [link.contact_id for link in incoming.contacts]
        matched: dict[int, set[str]] = defaultdict(set)
        linked = await self.session.execute(
            select(deal_contacts.c.deal_id, deal_contacts.c.contact_id).where(
                deal_contacts.c.run_id == self.run_id,
                deal_contacts.c.contact_id.in_(ids),
            )
        )
        for row in linked:
            matched[row.deal_id].add(f"contact_id:{row.contact_id}")
        source = communications.alias("incoming_communication")
        query = (
            select(
                deal_contacts.c.deal_id,
                communications.c.type,
                communications.c.normalized_value,
            )
            .select_from(
                deal_contacts.join(
                    communications,
                    and_(
                        communications.c.run_id == deal_contacts.c.run_id,
                        communications.c.contact_id == deal_contacts.c.contact_id,
                    ),
                ).join(
                    source,
                    and_(
                        source.c.run_id == communications.c.run_id,
                        source.c.type == communications.c.type,
                        source.c.normalized_value == communications.c.normalized_value,
                        or_(
                            source.c.type != "IM",
                            source.c.provider == communications.c.provider,
                        ),
                    ),
                )
            )
            .where(
                source.c.run_id == self.run_id,
                source.c.contact_id.in_(ids),
                source.c.normalized_value.is_not(None),
            )
            .distinct()
        )
        for row in await self.session.execute(query):
            matched[row.deal_id].add(f"{row.type}:{row.normalized_value}")
        if incoming.payments:
            keys = [
                (ref.kind, ref.namespace, ref.external_id) for ref in incoming.payments
            ]
            result = await self.session.execute(
                select(
                    deal_payment_refs.c.deal_id,
                    deal_payment_refs.c.payment_kind,
                    deal_payment_refs.c.external_id,
                ).where(
                    deal_payment_refs.c.run_id == self.run_id,
                    tuple_(
                        deal_payment_refs.c.payment_kind,
                        deal_payment_refs.c.namespace,
                        deal_payment_refs.c.external_id,
                    ).in_(keys),
                )
            )
            for row in result:
                matched[row.deal_id].add(
                    f"payment:{row.payment_kind}:{row.external_id}"
                )
        roots: dict[int, set[str]] = defaultdict(set)
        matched_ids = sorted(matched)
        for offset in range(0, len(matched_ids), 500):
            batch = matched_ids[offset : offset + 500]
            matches = await self.session.execute(
                select(deals.c.id, deals.c.merged_into_id).where(
                    deals.c.run_id == self.run_id, deals.c.id.in_(batch)
                )
            )
            for row in matches:
                roots[row.merged_into_id or row.id].update(matched[row.id])
        root_ids = sorted(roots)
        current = await self.deals.get_many(self.run_id, root_ids)
        pending_roots: set[int] = set()
        root_id = func.coalesce(deals.c.merged_into_id, deals.c.id)
        for offset in range(0, len(root_ids), 500):
            batch = root_ids[offset : offset + 500]
            rows = await self.session.execute(
                select(root_id)
                .select_from(
                    review_cases.join(
                        deals,
                        and_(
                            deals.c.run_id == review_cases.c.run_id,
                            deals.c.id == review_cases.c.incoming_deal_id,
                        ),
                    )
                )
                .where(
                    review_cases.c.run_id == self.run_id,
                    review_cases.c.status == "OPEN",
                    root_id.in_(batch),
                )
            )
            pending_roots.update(rows.scalars().all())
        result_candidates = []
        for deal_id, evidence in sorted(roots.items()):
            deal = current.get(deal_id)
            # Incoming IDs are freshly allocated. Existing negative relations
            # between selected roots are checked as a group before merging.
            if deal is None or deal.uid == incoming.uid:
                continue
            result_candidates.append(
                Candidate(
                    deal,
                    tuple(sorted(evidence)),
                    deal_id in pending_roots,
                    all(item.startswith("IM:") for item in evidence),
                )
            )
        return result_candidates

    async def absorbed(self, primary_id: int) -> list[Deal]:
        """Find records directly linked to the given primary."""
        result = await self.session.execute(
            select(deals.c.id).where(
                deals.c.run_id == self.run_id, deals.c.merged_into_id == primary_id
            )
        )
        ids: list[int] = list(result.scalars().all())
        return list((await self.deals.get_many(self.run_id, ids)).values())

    async def lock_deals(self, deal_ids: list[int]) -> None:
        """Acquire PostgreSQL row locks in ID order within the run."""
        ids = bindparam("lock_ids", value=deal_ids, type_=ARRAY(BigInteger))
        await self.session.execute(
            select(deals.c.id)
            .where(deals.c.run_id == self.run_id, deals.c.id == any_(ids))
            .order_by(deals.c.id)
            .with_for_update()
        )

    async def get_request(self, request_id: str) -> StoredRequest | None:
        """Fetch an earlier delivery result."""
        row = (
            (
                await self.session.execute(
                    select(requests).where(
                        requests.c.run_id == self.run_id,
                        requests.c.request_id == request_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return (
            StoredRequest(
                body=row.body, result=ProcessingResult.model_validate(row.result)
            )
            if row
            else None
        )

    async def save_request(self, request_id: str, record: StoredRequest) -> None:
        """Record the result of a unique request."""
        await self.session.execute(
            insert(requests).values(
                run_id=self.run_id,
                request_id=request_id,
                body=record.body,
                outcome=record.result.outcome,
                result=record.result.model_dump(mode="json"),
            )
        )

    async def get_review(self, review_id: UUID) -> ReviewCase | None:
        """Load the review case."""
        row = (
            (
                await self.session.execute(
                    select(review_cases).where(
                        review_cases.c.run_id == self.run_id,
                        review_cases.c.id == review_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return (
            ReviewCase(
                id=row.id,
                incoming_id=row.incoming_deal_id,
                candidate_ids=tuple(row.comparison["candidate_ids"]),
                status=row.status,
                resolution=row.resolution,
            )
            if row
            else None
        )

    async def save_review(self, case: ReviewCase) -> None:
        """Persist a review case and its resolution."""
        statement = pg_insert(review_cases).values(
            run_id=self.run_id,
            id=case.id,
            incoming_deal_id=case.incoming_id,
            comparison={"candidate_ids": case.candidate_ids},
            status=case.status,
            resolution=case.resolution,
        )
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[review_cases.c.run_id, review_cases.c.id],
                set_={
                    "status": case.status,
                    "resolution": case.resolution,
                    "version": review_cases.c.version + 1,
                },
            )
        )

    async def relate(self, left: int, right: int, kind: str) -> None:
        """Record a historical or negative relationship."""
        left, right = sorted((left, right))
        if left != right:
            await self.session.execute(
                pg_insert(deal_relations)
                .values(
                    run_id=self.run_id,
                    left_deal_id=left,
                    right_deal_id=right,
                    kind=kind,
                )
                .on_conflict_do_nothing()
            )

    async def are_distinct(self, left: int, right: int) -> bool:
        """Check prior distinct decisions against current roots."""
        left_ids = select(deals.c.id).where(
            deals.c.run_id == self.run_id,
            or_(deals.c.id == left, deals.c.merged_into_id == left),
        )
        right_ids = select(deals.c.id).where(
            deals.c.run_id == self.run_id,
            or_(deals.c.id == right, deals.c.merged_into_id == right),
        )
        query = (
            select(deal_relations.c.kind)
            .where(
                deal_relations.c.run_id == self.run_id,
                deal_relations.c.kind == "distinct",
                or_(
                    and_(
                        deal_relations.c.left_deal_id.in_(left_ids),
                        deal_relations.c.right_deal_id.in_(right_ids),
                    ),
                    and_(
                        deal_relations.c.left_deal_id.in_(right_ids),
                        deal_relations.c.right_deal_id.in_(left_ids),
                    ),
                ),
            )
            .limit(1)
        )
        return (await self.session.execute(query)).scalar_one_or_none() is not None

    def _distinct_root_pairs_query(self, deal_ids: list[int]) -> Select[Any, Any]:
        left = deals.alias("left_record")
        right = deals.alias("right_record")
        left_root = func.coalesce(left.c.merged_into_id, left.c.id)
        right_root = func.coalesce(right.c.merged_into_id, right.c.id)
        ids = bindparam("group_ids", value=deal_ids, type_=ARRAY(BigInteger))
        return (
            select(
                func.least(left_root, right_root), func.greatest(left_root, right_root)
            )
            .select_from(
                deal_relations.join(
                    left,
                    and_(
                        left.c.run_id == deal_relations.c.run_id,
                        left.c.id == deal_relations.c.left_deal_id,
                    ),
                ).join(
                    right,
                    and_(
                        right.c.run_id == deal_relations.c.run_id,
                        right.c.id == deal_relations.c.right_deal_id,
                    ),
                )
            )
            .where(
                deal_relations.c.run_id == self.run_id,
                deal_relations.c.kind == "distinct",
                left_root != right_root,
                left_root == any_(ids),
                right_root == any_(ids),
            )
        )

    async def any_distinct(self, deal_ids: list[int]) -> bool:
        """Check negative relationships for the entire group with one indexed query."""
        if len(deal_ids) < 2:
            return False
        query = self._distinct_root_pairs_query(deal_ids).limit(1)
        return (await self.session.execute(query)).first() is not None

    async def distinct_pairs(self, deal_ids: list[int]) -> list[tuple[int, int]]:
        """Return distinct current root pairs, without repeated historical links."""
        if len(deal_ids) < 2:
            return []
        rows = await self.session.execute(
            self._distinct_root_pairs_query(deal_ids).distinct()
        )
        return sorted((int(left), int(right)) for left, right in rows)

    async def audit(self, event_type: str, payload: dict[str, Any]) -> None:
        """Store an immutable operation event."""
        await self.session.execute(
            insert(audit_events).values(
                run_id=self.run_id,
                id=uuid4(),
                request_id=payload.get("request_id"),
                event_type=event_type,
                before=payload.get("before"),
                after=payload.get("after"),
                decision=payload,
            )
        )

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
        await self.session.execute(
            insert(run_items).values(
                run_id=self.run_id,
                ordinal=ordinal,
                request_id=result.request_id
                if result.request_id and await self.get_request(result.request_id)
                else None,
                scenario=scenario,
                body=body,
                outcome=result.outcome,
                result=result.model_dump(mode="json"),
                started_at=started_at,
                finished_at=finished_at,
            )
        )
        await self.session.execute(
            update(runs)
            .where(runs.c.id == self.run_id)
            .values(
                processed_requests=runs.c.processed_requests + 1, updated_at=func.now()
            )
        )
