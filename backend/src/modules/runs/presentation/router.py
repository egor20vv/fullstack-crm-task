"""Run progress HTTP endpoint."""

from typing import Annotated, Any
from uuid import UUID

from dishka import AsyncContainer
from dishka.integrations.fastapi import FromDishka
from fastapi import Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from common.http.router import create_router
from common.tasks import TaskManager
from kernel.application import IMediator
from modules.crm.application.input import ApplicationInput
from modules.runs.application.execution import (
    ExecuteRun,
    GetRunItems,
    ListRuns,
    StartRun,
)
from modules.runs.application.queries import GetRun
from modules.runs.domain.run import Run


router = create_router(prefix="/runs", tags=["runs"])


class StartRunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_index: int | None = Field(default=None, ge=0, strict=True)
    body: ApplicationInput | None = None

    @model_validator(mode="after")
    def validate_mode(self) -> "StartRunInput":
        """Require at most one explicit execution mode."""
        if self.scenario_index is not None and self.body is not None:
            raise ValueError("Select one execution mode")
        return self


@router.post("")
async def start_run(
    payload: StartRunInput,
    request: Request,
    mediator: FromDishka[IMediator],
    tasks: FromDishka[TaskManager],
    wait: bool = True,
) -> Run:
    """Start a new run from the original fixtures."""
    # Keep the original JSON for snapshots and idempotency. Pydantic conversion
    # would serialize Decimal and timestamps differently and insert defaults.
    raw = await request.json()
    run = await mediator.send(
        StartRun(
            scenario_index=payload.scenario_index,
            body=raw.get("body"),
            deferred=not wait,
        )
    )
    if not wait:
        command = ExecuteRun(
            run_id=run.uid.value,
            scenario_index=payload.scenario_index,
            body=raw.get("body"),
        )
        tasks.spawn(
            _execute(request.app.state.dishka_container, command),
            name=f"run:{run.uid.value}",
        )
    return run


async def _execute(root: AsyncContainer, command: ExecuteRun) -> None:
    async with root() as container:
        mediator = await container.get(IMediator)
        await mediator.send(command)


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
