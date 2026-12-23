"""Read scoped CRM records."""

from typing import Annotated, Any, Literal
from uuid import UUID

from dishka.integrations.fastapi import FromDishka
from fastapi import HTTPException, Query
from pydantic import BaseModel, Field, PositiveInt

from common.http.router import create_router
from kernel.application import IMediator
from modules.crm.application.queries import GetDeal
from modules.crm.application.service import CrmServiceFactory, StaleComparison
from modules.crm.domain.deal import Deal


router = create_router(prefix="/runs/{run_id}", tags=["crm"])


@router.get("/deals/{deal_id}")
async def get_deal(
    run_id: UUID, deal_id: PositiveInt, mediator: FromDishka[IMediator]
) -> Deal:
    """Get a deal by its original numeric ID within the given run."""
    return await mediator.send(GetDeal(run_id=run_id, deal_id=deal_id))


class ResolutionInput(BaseModel):
    operation_id: str = Field(min_length=1)
    action: Literal["merge", "distinct"]
    expected_versions: dict[int, int]
    primary_deal_id: PositiveInt | None = None
    choices: dict[str, Any] = Field(default_factory=dict)
    participant_ids: list[int] | None = None


@router.get("/reviews/{review_id}/comparison")
async def get_comparison(
    run_id: UUID,
    review_id: UUID,
    factory: FromDishka[CrmServiceFactory],
    participant_ids: Annotated[list[PositiveInt] | None, Query()] = None,
) -> dict[str, Any]:
    """Return current data and versions for manual review."""
    try:
        return await factory(run_id).comparison(review_id, participant_ids)
    except ValueError as error:
        raise HTTPException(
            404 if str(error) == "Review not found" else 422, detail=str(error)
        ) from error


@router.post("/reviews/{review_id}/resolve")
async def resolve_review(
    run_id: UUID,
    review_id: UUID,
    body: ResolutionInput,
    factory: FromDishka[CrmServiceFactory],
) -> dict[str, Any]:
    """Apply a merge or distinct decision if the comparison is current."""
    service = factory(run_id)
    try:
        return await service.resolve(
            review_id,
            body.operation_id,
            body.action,
            body.expected_versions,
            body.primary_deal_id,
            body.choices,
            body.participant_ids,
        )
    except StaleComparison as error:
        from fastapi.encoders import jsonable_encoder

        comparison = await service.comparison(review_id)
        raise HTTPException(
            409,
            detail=jsonable_encoder(
                {"code": "STALE_COMPARISON", "comparison": comparison}
            ),
        ) from error
    except ValueError as error:
        raise HTTPException(422, detail=str(error)) from error
