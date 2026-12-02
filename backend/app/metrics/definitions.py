"""Shared KPI definitions (Rob's decisions, 2026-12-02). Every surface (engine, report
builder, drill-down, live snapshot, API endpoints) builds its SQL from these, so one KPI
has one definition.

- Abandon Rate: inbound abandons longer than the short-abandon threshold
  / (inbound offered - short abandons). The same figure as True Abandon Rate.
- Contact (Contacts Reached, Contact Rate, RPC rate denominator): an outbound call
  answered by a live person. Voicemail (AMD) is not a contact.
- Per-hour rates (dials, throughput, contacts per hour): divide by elapsed hours, from
  the range start to the earlier of the range end and now.
- Escalation Rate: contacts transferred one or more times / completed.
- Dials: outbound calls that were placed. Calls never dialled (dial_outcome not_dialled:
  EXPIRED, OUTBOUND_* errors, preview discarded) are not dials or attempts. No Answer is
  split into no answer (rang out), busy, invalid number and network failure
  (app/metrics/dial_outcome.py).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import and_, case, func, or_

from app.db.models import Interaction
from app.metrics import dial_outcome as do

ESCALATION_MIN_TRANSFERS = 1


def elapsed_hours(date_from: datetime, date_to: datetime, now: Optional[datetime] = None) -> float:
    """Hours from ``date_from`` to min(``date_to``, now). 0 for a range entirely in the future."""
    now = now or datetime.now(timezone.utc)
    if date_from.tzinfo is None:
        date_from = date_from.replace(tzinfo=timezone.utc)
    if date_to.tzinfo is None:
        date_to = date_to.replace(tzinfo=timezone.utc)
    end = min(date_to, now)
    return max((end - date_from).total_seconds() / 3600.0, 0.0)


def per_hour(count: float, date_from: datetime, date_to: datetime, now: Optional[datetime] = None) -> float:
    hours = elapsed_hours(date_from, date_to, now)
    if hours <= 0:
        return 0.0
    return float(count) / hours


def escalated_condition() -> Any:
    return Interaction.transfer_count >= ESCALATION_MIN_TRANSFERS


# -- Abandon -------------------------------------------------------------------------


def inbound_offered_condition() -> Any:
    return Interaction.direction == "inbound"


def short_abandon_condition(short_abandon_seconds: Any) -> Any:
    return and_(
        Interaction.direction == "inbound",
        Interaction.abandoned.is_(True),
        Interaction.queue_time_seconds.is_not(None),
        Interaction.queue_time_seconds <= short_abandon_seconds,
    )


def counted_abandon_condition(short_abandon_seconds: Any) -> Any:
    """Abandons that count against Abandon Rate: inbound queue abandons longer than the
    threshold. (An Amazon Connect contact is abandoned only after it was queued.)"""
    return and_(
        Interaction.direction == "inbound",
        Interaction.abandoned.is_(True),
        Interaction.queue_time_seconds.is_not(None),
        Interaction.queue_time_seconds > short_abandon_seconds,
    )


def abandon_rate(counted: float, offered: float, short: float) -> Optional[float]:
    den = float(offered) - float(short)
    if den <= 0:
        return None
    return float(counted) * 100.0 / den


# -- Outbound contacts -----------------------------------------------------------------


def live_contact_condition() -> Any:
    """Outbound call answered by a live person (voicemail excluded)."""
    return and_(
        Interaction.direction == "outbound",
        Interaction.answered_at.is_not(None),
        Interaction.voicemail.is_not(True),
    )


def short_abandon_threshold(tenant_default_seconds: int) -> Any:
    """Each queue's short-abandon threshold, else the tenant's (needs an outer join to Queue)."""
    from app.db.models import Queue

    return func.coalesce(Queue.short_abandon_seconds, tenant_default_seconds)


def abandon_sums(short_abandon_seconds: Any) -> dict[str, Any]:
    """SUM(CASE ...) aggregates: counted abandons, inbound offered, short abandons."""
    return {
        "counted": func.coalesce(func.sum(case((counted_abandon_condition(short_abandon_seconds), 1), else_=0)), 0),
        "offered": func.coalesce(func.sum(case((inbound_offered_condition(), 1), else_=0)), 0),
        "short": func.coalesce(func.sum(case((short_abandon_condition(short_abandon_seconds), 1), else_=0)), 0),
    }


def abandon_rate_expr(sums: dict[str, Any]) -> Any:
    return sums["counted"] * 100.0 / func.nullif(sums["offered"] - sums["short"], 0)


# -- Outbound dials and outcomes -------------------------------------------------------

# Outcome metrics: count and rate (/ dials) of each dial outcome.
OUTCOME_COUNT_METRICS = {
    "outbound_no_answer_count": do.NO_ANSWER,
    "outbound_busy_count": do.BUSY,
    "outbound_invalid_number_count": do.INVALID_NUMBER,
    "outbound_network_failure_count": do.NETWORK_FAILURE,
    "outbound_not_dialled_count": do.NOT_DIALLED,
}
OUTCOME_RATE_METRICS = {
    "outbound_no_answer_rate": do.NO_ANSWER,
    "outbound_busy_rate": do.BUSY,
    "outbound_invalid_number_rate": do.INVALID_NUMBER,
    "outbound_network_failure_rate": do.NETWORK_FAILURE,
}


def dialled_condition() -> Any:
    """The call was placed (rows saved before dial_outcome existed count as placed)."""
    return or_(Interaction.dial_outcome.is_(None), Interaction.dial_outcome != do.NOT_DIALLED)


def dial_condition() -> Any:
    """An outbound dial: outbound and placed."""
    return and_(Interaction.direction == "outbound", dialled_condition())


def dial_outcome_condition(outcome: str) -> Any:
    """Outbound calls with this outcome. Rows saved before dial_outcome existed: an
    unanswered one counts as no answer (the old definition)."""
    cond = Interaction.dial_outcome == outcome
    if outcome == do.NO_ANSWER:
        cond = or_(cond, and_(Interaction.dial_outcome.is_(None), Interaction.abandoned.is_(True)))
    return and_(Interaction.direction == "outbound", cond)
