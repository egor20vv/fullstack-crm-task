"""Register run execution and history use cases."""

from kernel.application import IModule, IModuleContext
from modules.runs.application.execution import (
    ExecuteRunHandler,
    GetRunItemsHandler,
    ListRunsHandler,
    StartRunHandler,
)
from modules.runs.application.queries import GetRunHandler
from modules.runs.presentation.router import router
from modules.runs.providers import RunsProvider


class RunsModule(IModule):
    @property
    def name(self) -> str:
        """Return the stable module name."""
        return "runs"

    def load(self, ctx: IModuleContext) -> None:
        """Register run use cases and infrastructure."""
        ctx.add_provider(RunsProvider())
        ctx.add_handlers(
            GetRunHandler,
            StartRunHandler,
            ExecuteRunHandler,
            GetRunItemsHandler,
            ListRunsHandler,
        )
        ctx.add_router(router)


def create_module() -> RunsModule:
    """Construct the supporting execution context."""
    return RunsModule()
