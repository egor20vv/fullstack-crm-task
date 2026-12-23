"""Register the CRM bounded context."""

from kernel.application import IModule, IModuleContext
from modules.crm.application.queries import GetDealHandler, GetReferenceDataHandler
from modules.crm.presentation.router import router
from modules.crm.providers import CrmProvider


class CrmModule(IModule):
    @property
    def name(self) -> str:
        """Return the stable module name."""
        return "crm"

    def load(self, ctx: IModuleContext) -> None:
        """Register CRM use cases and infrastructure."""
        ctx.add_provider(CrmProvider())
        ctx.add_handlers(GetDealHandler, GetReferenceDataHandler)
        ctx.add_router(router)


def create_module() -> CrmModule:
    """Construct the CRM context."""
    return CrmModule()
