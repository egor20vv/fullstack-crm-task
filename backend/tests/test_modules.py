"""Module loader of the composition root."""

from common.modules import load_modules
from kernel.application.module import IModule, IModuleContext
from modules.crm import create_module as create_crm_module
from modules.crm.application.queries import GetDealHandler
from modules.runs import create_module as create_runs_module
from modules.runs.application.queries import GetRunHandler


class RecordingModule(IModule):
    """Module that records a startup hook."""

    def __init__(self) -> None:
        self.started = False

    @property
    def name(self) -> str:
        return "recording"

    def load(self, ctx: IModuleContext) -> None:
        async def startup(_runtime: object) -> None:
            self.started = True

        ctx.add_startup(startup)


def test_modules_attach_handlers_and_routers() -> None:
    """Root only calls load; the module registers itself."""
    bundle = load_modules([create_crm_module(), create_runs_module()])
    assert GetDealHandler in bundle.handlers
    assert GetRunHandler in bundle.handlers
    assert len(bundle.routers) == 2


def test_module_startup_hook_is_collected() -> None:
    """Lifespan hooks offered by a module reach the bundle."""
    module = RecordingModule()
    bundle = load_modules([module])
    assert len(bundle.startups) == 1
