"""Execute supplied scenarios and record each delivery in its run."""

from typing import Any
from uuid import UUID

import structlog
from attrs import define
from pydantic import Field

from kernel.application import (
    ApplicationException,
    Command,
    GeneralErrors,
    IHandler,
    Query,
    handles,
)
from kernel.domain import DateTime, IUnitOfWork
from modules.crm.application.input import InitialState
from modules.crm.application.service import CrmServiceFactory
from modules.crm.application.snapshots import describe_history
from modules.runs.domain.repository import IRunRepository
from modules.runs.domain.run import Run, RunStatus


class StartRun(Command[Run]):
    bodies: list[dict[str, Any]] = Field(min_length=1)
    deferred: bool = False


@handles(StartRun)
@define
class StartRunHandler(IHandler[StartRun, Run]):
    _repository: IRunRepository
    _uow: IUnitOfWork
    _crm: CrmServiceFactory

    async def handle(self, request: StartRun) -> Run:
        """Import fresh originals and process selected requests in order."""
        run = Run(
            status=RunStatus.QUEUED,
            total_requests=len(request.bodies),
        )
        async with self._uow:
            await self._repository.save(run)
        if request.deferred:
            return run
        return await ExecuteRunHandler(self._repository, self._uow, self._crm).handle(
            ExecuteRun(
                run_id=run.uid.value,
                bodies=request.bodies,
            )
        )


class ExecuteRun(StartRun):
    run_id: UUID


@handles(ExecuteRun)
@define
class ExecuteRunHandler(IHandler[ExecuteRun, Run]):
    _repository: IRunRepository
    _uow: IUnitOfWork
    _crm: CrmServiceFactory

    async def handle(self, request: ExecuteRun) -> Run:
        """Execute a queued run in its own transaction scope."""
        async with self._uow:
            run = await self._repository.get_by_id(request.run_id)
            if run is None:
                raise ApplicationException(GeneralErrors.NOT_FOUND, cause="run")
            if run.status != RunStatus.QUEUED:
                return run
            run.status = RunStatus.RUNNING
            run.started_at = DateTime.now()
            await self._repository.save(run)
        service = self._crm(request.run_id)
        try:
            async with self._uow:
                initial_state = await self._repository.initial_state()
            await service.seed(InitialState.model_validate(initial_state))
            for ordinal, body in enumerate(request.bodies):
                await service.process(body, ordinal=ordinal)
            status = RunStatus.COMPLETED
        except Exception:
            structlog.get_logger(__name__).exception(
                "run_failed", run_id=str(request.run_id)
            )
            status = RunStatus.FAILED
        async with self._uow:
            current = await self._repository.get_by_id(request.run_id)
            if current is None:
                raise RuntimeError("Run disappeared")
            current.status = status
            current.finished_at = DateTime.now()
            current.mark_updated()
            await self._repository.save(current)
        return current


class GetRunItems(Query[list[dict[str, Any]]]):
    run_id: UUID
    limit: int = Field(default=100, ge=1, le=500)
    after_ordinal: int | None = Field(default=None, ge=0)


@handles(GetRunItems)
@define
class GetRunItemsHandler(IHandler[GetRunItems, list[dict[str, Any]]]):
    _repository: IRunRepository

    async def handle(self, request: GetRunItems) -> list[dict[str, Any]]:
        """Read delivery history."""
        rows = await self._repository.items(
            request.run_id, request.limit, request.after_ordinal
        )
        return [
            {**row, "result": describe_history(row["result"])}
            if row.get("result")
            else row
            for row in rows
        ]


class ListRuns(Query[list[Run]]):
    limit: int = Field(default=100, ge=1, le=500)
    before: UUID | None = None


@handles(ListRuns)
@define
class ListRunsHandler(IHandler[ListRuns, list[Run]]):
    _repository: IRunRepository

    async def handle(self, request: ListRuns) -> list[Run]:
        """Read previous runs."""
        return await self._repository.list_runs(request.limit, request.before)
