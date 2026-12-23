"""Read an existing CRM deal within a run."""

from uuid import UUID

from attrs import define
from pydantic import BaseModel, PositiveInt

from kernel.application import (
    ApplicationException,
    GeneralErrors,
    IHandler,
    Query,
    handles,
)
from modules.crm.application.input import CURRENCIES
from modules.crm.domain.deal import Deal, ScopedId
from modules.crm.domain.repository import IDealRepository


class ReferenceData(BaseModel):
    stages: list[str]
    currencies: list[str]


class GetReferenceData(Query[ReferenceData]):
    pass


@handles(GetReferenceData)
@define
class GetReferenceDataHandler(IHandler[GetReferenceData, ReferenceData]):
    _repository: IDealRepository

    async def handle(self, request: GetReferenceData) -> ReferenceData:
        """Return the active server-side validation catalog."""
        return ReferenceData(
            stages=sorted(await self._repository.stage_catalog()),
            currencies=sorted(CURRENCIES),
        )


class GetDeal(Query[Deal]):
    run_id: UUID
    deal_id: PositiveInt


@handles(GetDeal)
@define
class GetDealHandler(IHandler[GetDeal, Deal]):
    _repository: IDealRepository

    async def handle(self, request: GetDeal) -> Deal:
        """Return the scoped deal or a not-found error."""
        deal = await self._repository.get_by_id(
            ScopedId(run_id=request.run_id, value=request.deal_id)
        )
        if deal is None:
            raise ApplicationException(
                GeneralErrors.NOT_FOUND, cause=f"deal {request.deal_id}"
            )
        return deal
