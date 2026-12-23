"""Classify candidate groups and choose the primary deal."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from modules.crm.domain.deal import Deal
from modules.crm.domain.merge import conflicts
from modules.crm.domain.names import NameMatch, compare_names, student_name


class Outcome(StrEnum):
    CREATED = "CREATED"
    AUTO_MERGED = "AUTO_MERGED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    REPLAYED = "REPLAYED"
    ERROR = "ERROR"


ACTIVE = {
    "NEW": 1,
    "CONTACTED": 2,
    "IN_PROGRESS": 3,
    "DEMO_SCHEDULED": 4,
    "PAYMENT_PENDING": 5,
}
type StageCatalog = dict[str, tuple[str, int | None]]
DEFAULT_STAGES: StageCatalog = {
    key: ("ACTIVE", priority) for key, priority in ACTIVE.items()
}
DEFAULT_STAGES.update({key: (key, None) for key in ("WON", "LOST", "DUPLICATE")})


def active(deal: Deal, stages: StageCatalog = DEFAULT_STAGES) -> bool:
    """Only working pipelines and stages may be primary."""
    semantics, priority = stages.get(deal.stage_id, ("UNKNOWN", None))
    return (
        deal.category_id in (1, 2, 3)
        and semantics == "ACTIVE"
        and priority is not None
        and deal.merged_into_id is None
    )


@dataclass(frozen=True)
class Candidate:
    deal: Deal
    evidence: tuple[str, ...]
    pending: bool = False
    weak: bool = False


@dataclass(frozen=True)
class Decision:
    outcome: Outcome
    reason: str
    primary_id: int | None = None
    participants: tuple[int, ...] = ()
    candidates: tuple[int, ...] = ()
    historical: tuple[int, ...] = ()
    conflicts: dict[str, list[Any]] = field(default_factory=dict)
    evidence: dict[int, tuple[str, ...]] = field(default_factory=dict)
    candidate_roles: dict[int, str] = field(default_factory=dict)
    primary_reason: str | None = None


def choose_primary(
    incoming: Deal, existing: list[Deal], stages: StageCatalog = DEFAULT_STAGES
) -> Deal | None:
    """Prefer existing active enrollment, then incoming enrollment, then existing sales."""
    options = primary_options([incoming, *existing], incoming.uid.value, stages)
    return options[0] if len(options) == 1 else None


def primary_options(
    group: list[Deal], incoming_id: int, stages: StageCatalog = DEFAULT_STAGES
) -> list[Deal]:
    """Return the best primary, with alternatives only for an exact rank tie."""
    working = [deal for deal in group if active(deal, stages)]
    enrollment = [deal for deal in working if deal.category_id == 3]
    if not compatible_group(group, stages):
        return []
    pool = enrollment or working
    existing = [deal for deal in pool if deal.uid.value != incoming_id]
    pool = existing or pool

    def rank(deal: Deal) -> tuple[int, datetime]:
        priority = stages[deal.stage_id][1]
        assert priority is not None
        return -priority, deal.created_at.value

    if not pool:
        return []
    best_rank = min(map(rank, pool))
    return [deal for deal in pool if rank(deal) == best_rank]


def compatible_group(group: list[Deal], stages: StageCatalog) -> bool:
    """Independent Sales regions may share a group only with active Enrollment."""
    regions = {deal.category_id for deal in group if deal.category_id in (1, 2)}
    return len(regions) <= 1 or any(
        deal.category_id == 3 and active(deal, stages) for deal in group
    )


def primary_explanation(primary: Deal, incoming_id: int) -> str:
    """Explain the established primary selection policy."""
    if primary.category_id == 3:
        return "Active Enrollment has priority"
    if primary.uid.value != incoming_id:
        return "Existing active sales process has priority"
    return "Only eligible active deal"


def decide(
    incoming: Deal, candidates: list[Candidate], stages: StageCatalog = DEFAULT_STAGES
) -> Decision:
    """Evaluate identity, pipelines, historical status and all group conflicts."""
    candidate_ids = tuple(candidate.deal.uid.value for candidate in candidates)
    evidence = {
        candidate.deal.uid.value: candidate.evidence for candidate in candidates
    }

    def result(
        outcome: Outcome,
        reason: str,
        *,
        primary: Deal | None = None,
        group: list[Deal] | None = None,
        historical: tuple[int, ...] = (),
        blocked: dict[str, list[Any]] | None = None,
    ) -> Decision:
        included = {deal.uid.value for deal in group or []}
        roles = {}
        for candidate in candidates:
            deal_id = candidate.deal.uid.value
            facts = evidence[deal_id]
            if deal_id in included:
                role = "INCLUDED"
            elif deal_id in historical:
                role = "HISTORICAL"
            elif "student_name:DIFFERENT" in facts:
                role = "DIFFERENT_STUDENT"
            elif "pipeline:independent" in facts:
                role = "INDEPENDENT_PIPELINE"
            elif candidate.pending:
                role = "PENDING_REVIEW"
            elif not active(candidate.deal, stages):
                role = "INACTIVE"
            else:
                role = "EXCLUDED"
            roles[deal_id] = role
        return Decision(
            outcome,
            reason,
            primary.uid.value if primary else None,
            tuple(deal.uid.value for deal in group or []),
            candidate_ids,
            historical,
            blocked or {},
            evidence,
            roles,
            primary_explanation(primary, incoming.uid.value) if primary else None,
        )

    incoming_name = student_name(
        incoming.custom_fields, incoming.title, incoming.comments
    )
    exact, uncertain = [], []
    for candidate in candidates:
        deal = candidate.deal
        name = student_name(deal.custom_fields, deal.title, deal.comments)
        match = compare_names(incoming_name.value, name.value)
        evidence[deal.uid.value] += (
            f"student_name:{'CONFLICT' if incoming_name.conflict or name.conflict else match.value}",
            f"stage:{deal.stage_id}",
        )
        if (
            incoming_name.conflict
            or name.conflict
            or match == NameMatch.REVIEW
            or (candidate.weak and match == NameMatch.MATCH)
        ):
            uncertain.append(candidate)
        elif match == NameMatch.MATCH:
            exact.append(candidate)
    enrollment = (incoming.category_id == 3 and active(incoming, stages)) or any(
        candidate.deal.category_id == 3 and active(candidate.deal, stages)
        for candidate in exact
    )

    def compatible(candidate: Candidate) -> bool:
        deal = candidate.deal
        return (
            enrollment
            or incoming.category_id not in (1, 2)
            or deal.category_id not in (1, 2)
            or incoming.category_id == deal.category_id
        )

    for candidate in exact + uncertain:
        if not compatible(candidate):
            evidence[candidate.deal.uid.value] += ("pipeline:independent",)
    exact = [candidate for candidate in exact if compatible(candidate)]
    uncertain = [candidate for candidate in uncertain if compatible(candidate)]
    working = [candidate for candidate in exact if active(candidate.deal, stages)]
    if not working:
        if uncertain:
            return result(
                Outcome.REVIEW_REQUIRED,
                "Ambiguous student identity",
                group=[candidate.deal for candidate in uncertain + exact],
            )
        if not exact:
            reason = "No matching student"
            if incoming_name.conflict or not incoming_name.value:
                reason += "; student name missing or ambiguous"
            return result(Outcome.CREATED, reason)
        if any(
            stages.get(candidate.deal.stage_id, ("UNKNOWN", None))[0] == "WON"
            for candidate in exact
        ):
            return result(
                Outcome.REVIEW_REQUIRED,
                "Completed sale requires review",
                group=[candidate.deal for candidate in exact],
            )
        if any(
            candidate.deal.category_id in (1, 2, 3)
            and stages.get(candidate.deal.stage_id, ("UNKNOWN", None))[0]
            not in ("LOST", "DUPLICATE")
            for candidate in exact
        ):
            return result(
                Outcome.REVIEW_REQUIRED,
                "Stage cannot be selected automatically",
                group=[candidate.deal for candidate in exact],
            )
        return result(
            Outcome.CREATED,
            "Historical matches only",
            historical=tuple(candidate.deal.uid.value for candidate in exact),
        )
    if not active(incoming, stages):
        return result(
            Outcome.REVIEW_REQUIRED,
            "Incoming stage cannot be merged automatically",
            group=[candidate.deal for candidate in working],
        )
    original_working = working
    safe = [
        candidate for candidate in working if not conflicts([incoming, candidate.deal])
    ]
    # A pending conflicting case may remain separate when the incoming deal
    # has an unambiguous compatible active match (DOMAIN_RULES section 7).
    if safe:
        working = [
            candidate
            for candidate in working
            if candidate in safe or not candidate.pending
        ]
        uncertain = [candidate for candidate in uncertain if not candidate.pending]
    existing = [candidate.deal for candidate in working]
    if not compatible_group([incoming, *existing], stages):
        return result(
            Outcome.REVIEW_REQUIRED,
            "Independent sales pipelines require active Enrollment",
            group=[candidate.deal for candidate in original_working + uncertain],
        )
    primary = choose_primary(incoming, existing, stages)
    blocked = conflicts([incoming, *existing])
    if uncertain:
        return result(
            Outcome.REVIEW_REQUIRED,
            "Ambiguous student identity",
            primary=primary,
            group=existing + [candidate.deal for candidate in uncertain],
            blocked=blocked,
        )
    if blocked or primary is None:
        return result(
            Outcome.REVIEW_REQUIRED,
            "Field conflict" if blocked else "Primary deal is ambiguous",
            primary=primary,
            group=existing,
            blocked=blocked,
        )
    primary_reason = primary_explanation(primary, incoming.uid.value)
    if len(existing) > 1:
        primary_reason += f"; selected stage {primary.stage_id} and creation date {primary.created_at.value.isoformat()}"
    return result(
        Outcome.AUTO_MERGED,
        f"Matching student and compatible active deals; {primary_reason}",
        primary=primary,
        group=existing,
    )
