"""Run progress HTTP endpoint."""

from typing import Annotated, Any
from uuid import UUID

from dishka.integrations.fastapi import FromDishka
from fastapi import Query

from common.http.router import create_router
from kernel.application import IMediator
from modules.runs.application.execution import GetRunItems, ListRuns, StartRun
from modules.runs.application.queries import GetRun
from modules.runs.domain.run import Run


router = create_router(prefix="/runs", tags=["runs"])


@router.post("")
async def start_run(request: StartRun, mediator: FromDishka[IMediator]) -> Run:
    """Start a new run from the original fixtures."""
    return await mediator.send(request)


@router.get("")
async def list_runs(
    mediator: FromDishka[IMediator],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    before: UUID | None = None,
) -> list[Run]:
    """List run history."""
    return await mediator.send(ListRuns(limit=limit, before=before))


@router.get("/{run_id}")
async def get_run(run_id: UUID, mediator: FromDishka[IMediator]) -> Run:
    """Retrieve execution progress for one isolated run."""
    return await mediator.send(GetRun(run_id=run_id))


@router.get("/{run_id}/items")
async def get_run_items(
    run_id: UUID,
    mediator: FromDishka[IMediator],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    after_ordinal: Annotated[int | None, Query(ge=0)] = None,
) -> list[dict[str, Any]]:
    """Retrieve results of every delivery in order."""
    return await mediator.send(
        GetRunItems(run_id=run_id, limit=limit, after_ordinal=after_ordinal)
    )
