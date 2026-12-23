"""Request-scoped CRM adapters."""

from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession

from kernel.domain import IUnitOfWork
from modules.crm.application.queries import GetDealHandler, GetReferenceDataHandler
from modules.crm.application.service import CrmService, CrmServiceFactory
from modules.crm.domain.repository import IDealRepository
from modules.crm.infrastructure.repository import SqlDealRepository
from modules.crm.infrastructure.store import SqlCrmStore


class CrmProvider(Provider):
    scope = Scope.REQUEST
    get_deal_handler = provide(GetDealHandler)
    get_reference_data_handler = provide(GetReferenceDataHandler)

    @provide
    def deal_repository(self, session: AsyncSession) -> IDealRepository:
        """Use the shared request session."""
        return SqlDealRepository(session)

    @provide
    def service_factory(
        self, session: AsyncSession, uow: IUnitOfWork
    ) -> CrmServiceFactory:
        """Build a scoped service using the shared request transaction resources."""
        from uuid import UUID

        def create(run_id: UUID) -> CrmService:
            return CrmService(SqlCrmStore(session, run_id), uow)

        return create
