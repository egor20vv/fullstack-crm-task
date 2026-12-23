"""Execute supplied scenarios and record each delivery in its run."""

import json
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from attrs import define
from pydantic import Field, model_validator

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
from modules.runs.domain.repository import IRunRepository
from modules.runs.domain.run import Run, RunStatus


def load_mock() -> dict[str, Any]:
    """Use the original assignment data in source and container layouts."""
    backend = Path(__file__).resolve().parents[4]
    path = backend.parent / "docs" / "raw_task" / "mock.json"
    if not path.is_file():
        path = backend / "docs" / "raw_task" / "mock.json"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


class StartRun(Command[Run]):
    scenario_index: int | None = Field(default=None, ge=0)
    body: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_mode(self) -> "StartRun":
        """Run all, one sample, or one manually entered request."""
        if self.scenario_index is not None and self.body is not None:
            raise ValueError("Select one execution mode")
        return self


@handles(StartRun)
@define
class StartRunHandler(IHandler[StartRun, Run]):
    _repository: IRunRepository
    _uow: IUnitOfWork
    _crm: CrmServiceFactory

    async def handle(self, request: StartRun) -> Run:
        """Import fresh originals and process selected requests in order."""
        fixture = load_mock()
        scenarios = fixture["requests"]
        if request.body is not None:
            scenarios = [{"scenario": "Manual request", "body": request.body}]
        elif request.scenario_index is not None:
            if request.scenario_index >= len(scenarios):
                raise ApplicationException(GeneralErrors.NOT_FOUND, cause="scenario")
            index = request.scenario_index
            selected = scenarios[index]
            prior = next(
                (
                    item
                    for item in scenarios[:index]
                    if item["body"]["request_id"] == selected["body"]["request_id"]
                ),
                None,
            )
            scenarios = [prior, selected] if prior is not None else [selected]
        run = Run(
            status=RunStatus.RUNNING,
            total_requests=len(scenarios),
            started_at=DateTime.now(),
        )
        async with self._uow:
            await self._repository.save(run)
        service = self._crm(run.uid.value)
        try:
            await service.seed(InitialState.model_validate(fixture["initial_state"]))
            for ordinal, scenario in enumerate(scenarios):
                await service.process(
                    scenario["body"], ordinal=ordinal, scenario=scenario["scenario"]
                )
            status = RunStatus.COMPLETED
        except Exception:
            structlog.get_logger(__name__).exception(
                "run_failed", run_id=str(run.uid.value)
            )
            status = RunStatus.FAILED
        async with self._uow:
            current = await self._repository.get_by_id(run.uid.value)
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
        return await self._repository.items(
            request.run_id, request.limit, request.after_ordinal
        )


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
