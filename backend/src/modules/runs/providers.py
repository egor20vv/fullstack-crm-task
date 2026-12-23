"""Request-scoped execution adapters."""

from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession

from modules.runs.application.execution import (
    ExecuteRunHandler,
    GetRunItemsHandler,
    ListRunsHandler,
    StartRunHandler,
)
from modules.runs.application.queries import GetRunHandler
from modules.runs.domain.repository import IRunRepository
from modules.runs.infrastructure.repository import SqlRunRepository


class RunsProvider(Provider):
    scope = Scope.REQUEST
    get_run_handler = provide(GetRunHandler)
    start_run_handler = provide(StartRunHandler)
    execute_run_handler = provide(ExecuteRunHandler)
    get_run_items_handler = provide(GetRunItemsHandler)
    list_runs_handler = provide(ListRunsHandler)

    @provide
    def run_repository(self, session: AsyncSession) -> IRunRepository:
        """Use the same session as the CRM context."""
        return SqlRunRepository(session)
