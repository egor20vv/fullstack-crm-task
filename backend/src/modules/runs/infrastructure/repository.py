"""SQL implementation of run persistence."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from kernel.domain import IdentityUUID
from modules.runs.domain.repository import IRunRepository
from modules.runs.domain.run import Run
from modules.runs.infrastructure.tables import run_initial_state, run_items, runs


class SqlRunRepository(IRunRepository):
    """Persist execution lifecycle in the shared transaction."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def initial_state(self) -> dict[str, Any]:
        """Read the baseline provisioned by database migration."""
        result = await self._session.execute(
            select(run_initial_state.c.data).where(run_initial_state.c.id == 1)
        )
        return dict(result.scalar_one())

    async def get_by_id(self, run_id: UUID) -> Run | None:
        """Load an existing run by its UUID."""
        result = await self._session.execute(select(runs).where(runs.c.id == run_id))
        row = result.mappings().one_or_none()
        if row is None:
            return None
        data = dict(row)
        data["uid"] = IdentityUUID(value=data.pop("id"))
        run = Run.model_validate(data)
        await self._populate_summary([run])
        return run

    async def save(self, run: Run) -> None:
        """Insert or update the run without committing independently."""
        data = run.model_dump(exclude={"uid", "summary"})
        statement = pg_insert(runs).values(id=run.uid.value, **data)
        statement = statement.on_conflict_do_update(
            index_elements=[runs.c.id],
            set_={field: statement.excluded[field] for field in data},
        )
        await self._session.execute(statement)

    async def items(
        self, run_id: UUID, limit: int, after_ordinal: int | None
    ) -> list[dict[str, Any]]:
        """Read immutable delivery history in execution order."""
        statement = select(run_items).where(run_items.c.run_id == run_id)
        if after_ordinal is not None:
            statement = statement.where(run_items.c.ordinal > after_ordinal)
        result = await self._session.execute(
            statement.order_by(run_items.c.ordinal).limit(limit)
        )
        return [dict(row) for row in result.mappings()]

    async def list_runs(self, limit: int, before: UUID | None) -> list[Run]:
        """Return existing runs newest first."""
        statement = select(runs)
        if before is not None:
            created_at = (
                await self._session.execute(
                    select(runs.c.created_at).where(runs.c.id == before)
                )
            ).scalar_one_or_none()
            if created_at is None:
                return []
            statement = statement.where(
                tuple_(runs.c.created_at, runs.c.id) < tuple_(created_at, before)
            )
        result = await self._session.execute(
            statement.order_by(runs.c.created_at.desc(), runs.c.id.desc()).limit(limit)
        )
        models = []
        for row in result.mappings():
            data = dict(row)
            data["uid"] = IdentityUUID(value=data.pop("id"))
            models.append(Run.model_validate(data))
        await self._populate_summary(models)
        return models

    async def _populate_summary(self, models: list[Run]) -> None:
        if not models:
            return
        by_id = {model.uid.value: model for model in models}
        result = await self._session.execute(
            select(run_items.c.run_id, run_items.c.outcome, func.count().label("total"))
            .where(run_items.c.run_id.in_(by_id))
            .group_by(run_items.c.run_id, run_items.c.outcome)
        )
        for row in result:
            if row.outcome is not None:
                by_id[row.run_id].summary[row.outcome] = row.total
