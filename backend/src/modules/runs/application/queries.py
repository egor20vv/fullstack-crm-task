"""Read a run and its execution progress."""

from uuid import UUID

from attrs import define

from kernel.application import (
    ApplicationException,
    GeneralErrors,
    IHandler,
    Query,
    handles,
)
from modules.runs.domain.repository import IRunRepository
from modules.runs.domain.run import Run


class GetRun(Query[Run]):
    run_id: UUID


@handles(GetRun)
@define
class GetRunHandler(IHandler[GetRun, Run]):
    _repository: IRunRepository

    async def handle(self, request: GetRun) -> Run:
        """Return the run or a not-found error."""
        run = await self._repository.get_by_id(request.run_id)
        if run is None:
            raise ApplicationException(
                GeneralErrors.NOT_FOUND, cause=f"run {request.run_id}"
            )
        return run
