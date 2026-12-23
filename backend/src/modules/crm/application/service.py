"""Transactional CRM application service for intake and manual resolution."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from itertools import combinations
from typing import Any, Protocol
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy.exc import DBAPIError

from kernel.domain import IUnitOfWork
from modules.crm.application.input import (
    ApplicationInput,
    ContactReferenceInput,
    DealFields,
    InitialState,
)
from modules.crm.application.snapshots import describe_history, with_student_identity
from modules.crm.application.store import (
    CrmStore,
    ProcessingResult,
    ReviewCase,
    StoredRequest,
)
from modules.crm.domain.deal import Deal, DealContact, ScopedId
from modules.crm.domain.decision import (
    Outcome,
    decide,
    primary_explanation,
    primary_options,
)
from modules.crm.domain.merge import manual_conflict_options, merge_into
from modules.crm.domain.names import NameMatch, compare_names, student_name


class StaleComparison(Exception):
    """The manager must re-open the comparison with current versions."""


class InvalidApplication(ValueError):
    """Invalid input or an unknown CRM reference."""


class CrmServiceFactory(Protocol):
    def __call__(self, run_id: UUID) -> "CrmService":
        """Construct the service for a given run scope."""
        ...


class CrmService:
    def __init__(self, store: CrmStore, uow: IUnitOfWork) -> None:
        self.store = store
        self.uow = uow

    async def seed(self, state: InitialState) -> None:
        """Import the original state without resolving existing duplicates."""
        async with self.uow:
            for file in state.files:
                await self.store.save_file(file)
            for contact in state.contacts:
                await self.store.save_contact(
                    contact.to_contact(
                        ScopedId(run_id=self.store.run_id, value=contact.id)
                    )
                )
            for deal in state.deals:
                await self.store.save_deal(
                    await self._materialize(
                        deal, ScopedId(run_id=self.store.run_id, value=deal.id)
                    )
                )

    async def _materialize(self, payload: DealFields, uid: ScopedId) -> Deal:
        links = []
        for link in payload.contacts:
            if not isinstance(link.contact, ContactReferenceInput):
                contact_uid = await self.store.allocate("contacts")
                await self.store.save_contact(link.contact.to_contact(contact_uid))
                contact_id = contact_uid.value
            else:
                contact_id = link.contact.id
                if await self.store.get_contact(contact_id) is None:
                    raise InvalidApplication(f"Unknown contact {contact_id}")
            links.append(
                DealContact(
                    contact_id=contact_id, is_primary=link.is_primary, sort=link.sort
                )
            )
        deal = payload.to_deal(uid, tuple(links))
        for file in deal.files:
            if not await self.store.file_exists(file.file_id):
                raise InvalidApplication(f"Unknown file {file.file_id}")
        return deal

    @staticmethod
    def _snapshot(deals: list[Deal]) -> dict[int, Any]:
        return {
            deal.uid.value: with_student_identity(deal.model_dump(mode="json"))
            for deal in deals
        }

    async def _merge(
        self,
        primary: Deal,
        others: list[Deal],
        choices: dict[str, Any] | None = None,
        before: dict[int, Any] | None = None,
    ) -> list[Deal]:
        picked = dict(choices or {})
        selected_name = picked.pop("student_name", None)
        merged = merge_into(primary, others, picked)
        if selected_name is not None:
            for field in (
                "student_name",
                "student_first_name",
                "student_last_name",
                "student_legal_name",
            ):
                merged.custom_fields.pop(field, None)
            merged.custom_fields["student_name"] = selected_name
        changed = [merged]
        for other in others:
            descendants = await self.store.absorbed(other.uid.value)
            if before is not None:
                before.update(self._snapshot(descendants))
            changed.extend(descendants)
            changed.append(other.model_copy(deep=True))
        await self.store.lock_deals([deal.uid.value for deal in changed])
        for other in changed[1:]:
            other.mark_duplicate(merged.uid)
        # Update the primary first; DB checks are deferred to the commit.
        for deal in changed:
            await self.store.save_deal(deal)
        return changed

    async def process(
        self,
        body: dict[str, Any],
        ordinal: int | None = None,
        scenario: str | None = None,
    ) -> ProcessingResult:
        """Process a delivery atomically; retry serializable conflicts."""
        request_id = (
            body.get("request_id") if isinstance(body.get("request_id"), str) else None
        )
        reason = "Transaction retry limit exceeded"
        error_code = "INTERNAL_ERROR"
        started_at = datetime.now(UTC)
        for attempt in range(3):
            try:
                async with self.uow:
                    result = await self._process(body)
                    if ordinal is not None:
                        await self.store.record_delivery(
                            ordinal,
                            scenario,
                            body,
                            result,
                            started_at,
                            datetime.now(UTC),
                        )
                    return result
            except DBAPIError as error:
                if (
                    getattr(error.orig, "sqlstate", None) in ("40001", "40P01", "23505")
                    and attempt < 2
                ):
                    continue
                reason = "Database transaction failed"
                break
            except (InvalidApplication, ValidationError) as error:
                reason = str(error)
                error_code = "VALIDATION_ERROR"
                break
            except Exception as error:
                reason = f"Processing failed: {type(error).__name__}"
                break
        result = ProcessingResult(
            request_id=request_id,
            outcome=Outcome.ERROR,
            reason=reason,
            error_code=error_code,
        )
        async with self.uow:
            if request_id and await self.store.get_request(request_id) is None:
                await self.store.save_request(
                    request_id, StoredRequest(body=body, result=result)
                )
            if ordinal is not None:
                await self.store.record_delivery(
                    ordinal, scenario, body, result, started_at, datetime.now(UTC)
                )
        return result

    async def _process(self, body: dict[str, Any]) -> ProcessingResult:
        raw_id = body.get("request_id")
        if (
            isinstance(raw_id, str)
            and (prior := await self.store.get_request(raw_id)) is not None
        ):
            if json.dumps(prior.body, sort_keys=True) != json.dumps(
                body, sort_keys=True
            ):
                return ProcessingResult(
                    request_id=raw_id,
                    outcome=Outcome.ERROR,
                    reason="Request ID already used with a different body",
                    error_code="IDEMPOTENCY_CONFLICT",
                )
            return prior.result.model_copy(
                deep=True,
                update={
                    "outcome": Outcome.REPLAYED,
                    "original_outcome": prior.result.outcome,
                },
            )
        payload = ApplicationInput.model_validate(body)
        stages = await self.store.stage_catalog()
        if payload.stage_id not in stages:
            raise InvalidApplication("Unsupported stage")
        incoming = await self._materialize(payload, await self.store.allocate("deals"))
        candidates = await self.store.candidates(incoming)
        decision = decide(incoming, candidates, stages)
        found = {candidate.deal.uid.value: candidate.deal for candidate in candidates}
        group = [found[deal_id] for deal_id in decision.participants]
        before = self._snapshot([incoming, *found.values()])
        await self.store.save_deal(incoming)
        outcome, reason = decision.outcome, decision.reason
        review_id = None
        changed = [incoming]
        if outcome == Outcome.AUTO_MERGED:
            assert decision.primary_id is not None
            primary = (
                incoming
                if decision.primary_id == incoming.uid.value
                else found[decision.primary_id]
            )
            participants = [incoming, *group]
            if await self.store.any_distinct([deal.uid.value for deal in participants]):
                outcome, reason = (
                    Outcome.REVIEW_REQUIRED,
                    "Previously distinguished deals",
                )
            else:
                changed = await self._merge(
                    primary,
                    [deal for deal in participants if deal.uid != primary.uid],
                    before=before,
                )
        if outcome == Outcome.REVIEW_REQUIRED:
            review_id = uuid4()
            await self.store.save_review(
                ReviewCase(
                    id=review_id,
                    incoming_id=incoming.uid.value,
                    candidate_ids=decision.participants,
                )
            )
        for historical in decision.historical:
            await self.store.relate(incoming.uid.value, historical, "historical")
        result = ProcessingResult(
            request_id=payload.request_id,
            outcome=outcome,
            reason=reason,
            incoming_id=incoming.uid.value,
            primary_id=decision.primary_id,
            candidate_ids=decision.candidates,
            evidence=decision.evidence,
            candidate_roles=decision.candidate_roles,
            primary_reason=decision.primary_reason,
            conflicts=decision.conflicts,
            review_id=review_id,
            before=before,
            after=self._snapshot(changed),
        )
        await self.store.save_request(
            payload.request_id, StoredRequest(body=deepcopy(body), result=result)
        )
        await self.store.audit("request", result.model_dump(mode="json"))
        return result

    async def _current(self, deal_id: int) -> Deal:
        deal = await self.store.get_deal(deal_id)
        if deal is None:
            raise ValueError("Deal not found")
        if deal.merged_into_id is not None:
            primary = await self.store.get_deal(deal.merged_into_id)
            if primary is None or primary.merged_into_id is not None:
                raise ValueError("Invalid primary link")
            return primary
        return deal

    async def deal_details(self, deal_id: int) -> dict[str, Any]:
        """Read the original and current deal with linked metadata and historical records."""
        deal = await self.store.get_deal(deal_id)
        if deal is None:
            raise ValueError("Deal not found")
        current = await self._current(deal_id)
        historical = await self.store.historical_deals(current.uid.value)
        metadata = await self._metadata([deal, current, *historical])
        return {
            "deal": with_student_identity(deal.model_dump(mode="json")),
            "current": with_student_identity(current.model_dump(mode="json")),
            "historical": self._snapshot(historical),
            **metadata,
        }

    async def _metadata(self, group: list[Deal]) -> dict[str, Any]:
        contact_ids = {link.contact_id for item in group for link in item.contacts}
        file_ids = {ref.file_id for item in group for ref in item.files}
        contacts = {
            key: value.model_dump(mode="json")
            for key in sorted(contact_ids)
            if (value := await self.store.get_contact(key)) is not None
        }
        files = {
            key: document.model_dump(mode="json")
            for key in sorted(file_ids)
            if (document := await self.store.get_file(key)) is not None
        }
        return {"contacts": contacts, "files": files}

    async def _comparison(
        self, case: ReviewCase
    ) -> tuple[list[Deal], dict[str, list[Any]]]:
        group = list(
            {
                deal.uid.value: deal
                for deal in [
                    await self._current(deal_id)
                    for deal_id in (case.incoming_id, *case.candidate_ids)
                ]
            }.values()
        )
        return group, self._manual_conflicts(group)

    @staticmethod
    def _manual_conflicts(group: list[Deal]) -> dict[str, list[Any]]:
        blocked = manual_conflict_options(group)
        names = [
            student_name(deal.custom_fields, deal.title, deal.comments)
            for deal in group
        ]
        values = list(
            dict.fromkeys(
                value
                for name in names
                for value in (name.alternatives if name.conflict else (name.value,))
                if value
            )
        )
        if values and (
            any(name.conflict for name in names)
            or any(
                compare_names(a, b) != NameMatch.MATCH
                for a, b in combinations(values, 2)
            )
        ):
            blocked["student_name"] = values
        return blocked

    async def comparison(
        self, review_id: UUID, participant_ids: list[int] | None = None
    ) -> dict[str, Any]:
        """Return current roots, values and versions for manual review."""
        for attempt in range(3):
            try:
                async with self.uow:
                    return await self._comparison_response(review_id, participant_ids)
            except DBAPIError as error:
                if (
                    getattr(error.orig, "sqlstate", None) not in ("40001", "40P01")
                    or attempt == 2
                ):
                    raise
        raise RuntimeError("Comparison retry limit exceeded")

    async def _close_merged_review(
        self, case: ReviewCase, group: list[Deal]
    ) -> dict[str, Any]:
        snapshot = self._snapshot(group)
        case.status = "RESOLVED"
        case.resolution = {
            "operation_id": str(uuid4()),
            "action": "already_merged",
            "primary_id": group[0].uid.value,
            "before": snapshot,
            "after": snapshot,
        }
        await self.store.save_review(case)
        await self.store.audit("review", case.resolution)
        return case.resolution

    async def _comparison_response(
        self, review_id: UUID, participant_ids: list[int] | None
    ) -> dict[str, Any]:
        case = await self.store.get_review(review_id)
        if case is None:
            raise ValueError("Review not found")
        group, blocked = await self._comparison(case)
        if case.resolution is None and len(group) == 1:
            await self._close_merged_review(case, group)
        incoming_id = (await self._current(case.incoming_id)).uid.value
        selected = group
        if participant_ids is not None and case.status != "RESOLVED":
            selected = [deal for deal in group if deal.uid.value in participant_ids]
            if {deal.uid.value for deal in selected} != set(participant_ids):
                raise ValueError("Invalid participants")
            blocked = self._manual_conflicts(selected)
        stages = await self.store.stage_catalog()
        distinct_pairs = (
            await self.store.distinct_pairs([deal.uid.value for deal in selected])
            if case.status != "RESOLVED"
            else []
        )
        eligible = (
            primary_options(selected, case.incoming_id, stages)
            if len(selected) > 1 and case.status != "RESOLVED" and not distinct_pairs
            else []
        )
        primary_reason = (
            primary_explanation(eligible[0], case.incoming_id)
            if len(eligible) == 1
            else None
        )
        return {
            "review_id": str(case.id),
            "status": case.status,
            "incoming_id": incoming_id,
            "allowed_primary_ids": [deal.uid.value for deal in eligible],
            "distinct_pairs": distinct_pairs,
            "merge_blocked_reason": "Previously distinguished deals"
            if distinct_pairs
            else None,
            "primary_reason": primary_reason,
            "deals": self._snapshot(group),
            "versions": {deal.uid.value: deal.version for deal in group},
            "conflicts": blocked,
            "resolution": describe_history(case.resolution)
            if case.resolution
            else None,
            **await self._metadata(group),
        }

    async def resolve(
        self,
        review_id: UUID,
        operation_id: str,
        action: str,
        versions: dict[int, int],
        primary_id: int | None = None,
        choices: dict[str, Any] | None = None,
        participant_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """Retry a serializable review conflict against fresh versions."""
        for attempt in range(3):
            try:
                return await self._resolve_once(
                    review_id,
                    operation_id,
                    action,
                    versions,
                    primary_id,
                    choices,
                    participant_ids,
                )
            except DBAPIError as error:
                if getattr(error.orig, "sqlstate", None) not in ("40001", "40P01"):
                    raise
                if attempt == 2:
                    raise StaleComparison("Comparison is outdated") from error
        raise StaleComparison("Comparison is outdated")

    async def _resolve_once(
        self,
        review_id: UUID,
        operation_id: str,
        action: str,
        versions: dict[int, int],
        primary_id: int | None = None,
        choices: dict[str, Any] | None = None,
        participant_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """Apply a manual decision on current versions in one transaction."""
        async with self.uow:
            case = await self.store.get_review(review_id)
            if case is None:
                raise ValueError("Review not found")
            if case.resolution is not None:
                return case.resolution
            group, _ = await self._comparison(case)
            if versions != {deal.uid.value: deal.version for deal in group}:
                raise StaleComparison("Comparison is outdated")
            await self.store.lock_deals([deal.uid.value for deal in group])
            if len(group) == 1:
                return await self._close_merged_review(case, group)
            before = self._snapshot(group)
            changed = group
            if action == "distinct":
                incoming = await self._current(case.incoming_id)
                for deal in group:
                    if deal.uid != incoming.uid:
                        await self.store.relate(
                            incoming.uid.value, deal.uid.value, "distinct"
                        )
            elif action == "merge":
                stages = await self.store.stage_catalog()
                selected = [
                    deal
                    for deal in group
                    if participant_ids is None or deal.uid.value in participant_ids
                ]
                if (
                    len(selected) < 2
                    or (await self._current(case.incoming_id)).uid
                    not in [deal.uid for deal in selected]
                    or (
                        participant_ids is not None
                        and set(participant_ids)
                        != {deal.uid.value for deal in selected}
                    )
                ):
                    raise ValueError("Invalid primary or participants")
                if await self.store.any_distinct([deal.uid.value for deal in selected]):
                    raise ValueError("Previously distinguished deals")
                eligible = primary_options(selected, case.incoming_id, stages)
                if primary_id is None and len(eligible) == 1:
                    primary_id = eligible[0].uid.value
                primary = next(
                    (deal for deal in eligible if deal.uid.value == primary_id), None
                )
                if primary is None:
                    raise ValueError("Invalid primary for the selected group")
                values = dict(choices or {})
                blocked = self._manual_conflicts(selected)
                if set(values) - set(blocked):
                    raise ValueError("Unknown conflict choice")
                if "financial" in values and isinstance(values["financial"], dict):
                    pair = dict(values["financial"])
                    if pair.get("opportunity") is not None:
                        try:
                            amount = Decimal(str(pair["opportunity"]))
                        except (InvalidOperation, ValueError) as error:
                            raise ValueError("Invalid financial choice") from error
                        if not amount.is_finite():
                            raise ValueError("Invalid financial choice")
                        pair["opportunity"] = amount
                    values["financial"] = pair
                if "student_name" in blocked and (
                    values.get("student_name") not in blocked["student_name"]
                ):
                    raise ValueError("Select the student name")
                changed = await self._merge(
                    primary,
                    [deal for deal in selected if deal.uid != primary.uid],
                    values,
                    before=before,
                )
            else:
                raise ValueError("Invalid review action")
            case.status = "RESOLVED"
            case.resolution = {
                "operation_id": operation_id,
                "action": action,
                "primary_id": primary_id,
                "before": before,
                "after": self._snapshot(changed),
            }
            if action == "merge":
                case.resolution["choices"] = json.loads(
                    json.dumps(choices or {}, default=str)
                )
            await self.store.save_review(case)
            await self.store.audit("review", case.resolution)
            return case.resolution
