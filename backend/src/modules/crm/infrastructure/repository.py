"""SQL implementation of the deal repository."""

from collections import defaultdict
from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from modules.crm.domain.contacts import FileRef, PaymentRef
from modules.crm.domain.deal import Deal, DealContact, ScopedId
from modules.crm.domain.decision import StageCatalog
from modules.crm.domain.repository import IDealRepository
from modules.crm.infrastructure.tables import (
    deal_contacts,
    deal_files,
    deal_payment_refs,
    deals,
    entity_counters,
    stages,
)


class SqlDealRepository(IDealRepository):
    """Every query includes the run scope."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def stage_catalog(self) -> StageCatalog:
        """Fetch current stage definitions."""
        return {
            row.id: (row.semantics, row.priority)
            for row in await self._session.execute(select(stages))
        }

    async def get_by_id(self, uid: ScopedId) -> Deal | None:
        """Load a deal and its contact links in the same scope."""
        return (await self.get_many(uid.run_id, [uid.value])).get(uid.value)

    async def get_many(self, run_id: UUID, ids: Iterable[int]) -> dict[int, Deal]:
        """Load deals and their relationships in bounded batches without N+1 queries."""
        unique_ids = sorted(set(ids))
        found: dict[int, Deal] = {}
        for offset in range(0, len(unique_ids), 500):
            batch = unique_ids[offset : offset + 500]
            rows = (
                (
                    await self._session.execute(
                        select(deals).where(
                            deals.c.run_id == run_id, deals.c.id.in_(batch)
                        )
                    )
                )
                .mappings()
                .all()
            )
            links: dict[int, list[DealContact]] = defaultdict(list)
            payments: dict[int, list[PaymentRef]] = defaultdict(list)
            files: dict[int, list[FileRef]] = defaultdict(list)
            contacts_result = await self._session.execute(
                select(deal_contacts)
                .where(
                    deal_contacts.c.run_id == run_id, deal_contacts.c.deal_id.in_(batch)
                )
                .order_by(deal_contacts.c.sort, deal_contacts.c.contact_id)
            )
            for link in contacts_result:
                links[link.deal_id].append(
                    DealContact(
                        contact_id=link.contact_id,
                        is_primary=link.is_primary,
                        sort=link.sort,
                    )
                )
            payment_result = await self._session.execute(
                select(deal_payment_refs).where(
                    deal_payment_refs.c.run_id == run_id,
                    deal_payment_refs.c.deal_id.in_(batch),
                )
            )
            for payment in payment_result:
                payments[payment.deal_id].append(
                    PaymentRef(
                        kind=payment.payment_kind,
                        external_id=payment.external_id,
                        namespace=payment.namespace,
                    )
                )
            file_result = await self._session.execute(
                select(deal_files).where(
                    deal_files.c.run_id == run_id, deal_files.c.deal_id.in_(batch)
                )
            )
            for file in file_result:
                files[file.deal_id].append(
                    FileRef(
                        role=file.role, file_id=file.file_id, is_current=file.is_current
                    )
                )
            for row in rows:
                data = dict(row)
                deal_id = int(data.pop("id"))
                data.pop("run_id")
                found[deal_id] = Deal.model_validate(
                    {
                        **data,
                        "uid": ScopedId(run_id=run_id, value=deal_id),
                        "contacts": tuple(links[deal_id]),
                        "payments": tuple(payments[deal_id]),
                        "files": tuple(files[deal_id]),
                    }
                )
        return found

    async def save(self, deal: Deal) -> None:
        """Upsert a scoped deal and replace its contact links atomically."""
        data = deal.model_dump(exclude={"uid", "contacts", "payments", "files"})
        statement = pg_insert(deals).values(
            run_id=deal.uid.run_id, id=deal.uid.value, **data
        )
        statement = statement.on_conflict_do_update(
            index_elements=[deals.c.run_id, deals.c.id],
            set_={field: statement.excluded[field] for field in data},
        )
        await self._session.execute(statement)
        await self._session.execute(
            delete(deal_contacts).where(
                deal_contacts.c.run_id == deal.uid.run_id,
                deal_contacts.c.deal_id == deal.uid.value,
            )
        )
        for table, rows in (
            (
                deal_payment_refs,
                [
                    {
                        "payment_kind": payment.kind,
                        "namespace": payment.namespace,
                        "external_id": payment.external_id,
                    }
                    for payment in deal.payments
                ],
            ),
            (deal_files, [file.model_dump() for file in deal.files]),
        ):
            await self._session.execute(
                delete(table).where(
                    table.c.run_id == deal.uid.run_id, table.c.deal_id == deal.uid.value
                )
            )
            if rows:
                await self._session.execute(
                    insert(table),
                    [
                        {"run_id": deal.uid.run_id, "deal_id": deal.uid.value, **row}
                        for row in rows
                    ],
                )
        await self._session.execute(
            insert(deal_contacts),
            [
                {
                    "run_id": deal.uid.run_id,
                    "deal_id": deal.uid.value,
                    **contact.model_dump(),
                }
                for contact in deal.contacts
            ],
        )

    async def allocate_id(self, run_id: UUID) -> ScopedId:
        """Allocate above both imported IDs and previously reserved IDs."""
        max_id = (
            select(func.coalesce(func.max(deals.c.id), 0) + 1)
            .where(deals.c.run_id == run_id)
            .scalar_subquery()
        )
        statement = pg_insert(entity_counters).values(
            run_id=run_id, entity="deals", last_id=max_id
        )
        returning = statement.on_conflict_do_update(
            index_elements=[entity_counters.c.run_id, entity_counters.c.entity],
            set_={
                "last_id": func.greatest(
                    entity_counters.c.last_id + 1, statement.excluded.last_id
                )
            },
        ).returning(entity_counters.c.last_id)
        result = await self._session.execute(returning)
        return ScopedId(run_id=run_id, value=result.scalar_one())
