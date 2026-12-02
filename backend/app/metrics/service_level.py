"""Service Level calculation methods.

Service Level can be calculated three ways. The tenant picks a default
(Tenant.settings["service_level_method"]) and each view (dashboard widget,
report, wallboard, API call) can override it.

All three methods share one population: inbound contacts that entered a
queue (queue_time_seconds present) on a synced Queue row. They share one
numerator: those contacts answered by an agent within the target.

- answered:            met / answered
- offered:             met / offered                      (every abandon counts against SL)
- offered_minus_short: met / (offered - short abandons)   (abandons within the short-abandon
                                                            threshold are ignored)
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from sqlalchemy import and_, case, func, literal

from app.db.models import Interaction

SL_ANSWERED = "answered"
SL_OFFERED = "offered"
SL_OFFERED_MINUS_SHORT = "offered_minus_short"

SL_METHODS: dict[str, dict[str, str]] = {
    SL_ANSWERED: {
        "label": "Answered in target / answered",
        "formula": "Inbound calls answered within target / inbound calls answered x 100",
        "note": "Abandoned calls do not affect Service Level.",
    },
    SL_OFFERED: {
        "label": "Answered in target / offered",
        "formula": "Inbound calls answered within target / inbound calls offered x 100",
        "note": "Every abandoned call lowers Service Level.",
    },
    SL_OFFERED_MINUS_SHORT: {
        "label": "Answered in target / (offered - short abandons)",
        "formula": "Inbound calls answered within target / (inbound calls offered - short abandons) x 100",
        "note": "Abandons within the short-abandon threshold are ignored; longer abandons lower Service Level.",
    },
}

# Default when a tenant has not chosen: the historical engine and report definition.
DEFAULT_SL_METHOD = SL_ANSWERED


def is_valid_method(method: Optional[str]) -> bool:
    return bool(method) and method in SL_METHODS


def tenant_default_method(settings: Optional[Mapping[str, Any]]) -> str:
    raw = (settings or {}).get("service_level_method") if isinstance(settings, Mapping) else None
    return raw if is_valid_method(raw) else DEFAULT_SL_METHOD


def resolve_method(requested: Optional[str], settings: Optional[Mapping[str, Any]]) -> str:
    """The view's choice when valid, otherwise the tenant default."""
    if is_valid_method(requested):
        return str(requested)
    return tenant_default_method(settings)


def method_options() -> list[dict[str, str]]:
    return [{"id": k, **v} for k, v in SL_METHODS.items()]


# -- SQL building blocks --------------------------------------------------------------


def sl_conditions(target_seconds: Any, short_abandon_seconds: Any) -> dict[str, Any]:
    """Row predicates. ``target_seconds`` and ``short_abandon_seconds`` are SQL expressions
    (usually Queue.sla_target_seconds and Queue.short_abandon_seconds) or ints.

    A contact with no target (no matching Queue row under an outer join) is outside the
    population, so numerator and denominator always cover the same contacts."""
    if isinstance(target_seconds, (int, float)):
        target_seconds = literal(target_seconds)
    if isinstance(short_abandon_seconds, (int, float)):
        short_abandon_seconds = literal(short_abandon_seconds)
    offered = and_(
        Interaction.direction == "inbound",
        Interaction.queue_time_seconds.is_not(None),
        target_seconds.is_not(None),
    )
    answered = and_(offered, Interaction.answered_at.is_not(None))
    met = and_(answered, Interaction.queue_time_seconds <= target_seconds)
    short = and_(
        offered,
        Interaction.answered_at.is_(None),
        Interaction.abandoned.is_(True),
        Interaction.queue_time_seconds <= short_abandon_seconds,
    )
    return {"offered": offered, "answered": answered, "met": met, "short": short}


def sl_sums(target_seconds: Any, short_abandon_seconds: Any) -> dict[str, Any]:
    """SUM(CASE ...) aggregates for met, answered, offered and short abandons."""
    conds = sl_conditions(target_seconds, short_abandon_seconds)
    return {k: func.coalesce(func.sum(case((c, 1), else_=0)), 0) for k, c in conds.items()}


def sl_denominator_expr(method: str, sums: Mapping[str, Any]) -> Any:
    if method == SL_OFFERED:
        return sums["offered"]
    if method == SL_OFFERED_MINUS_SHORT:
        return sums["offered"] - sums["short"]
    return sums["answered"]


def sl_percent_expr(method: str, sums: Mapping[str, Any]) -> Any:
    """SQL expression: met * 100 / denominator, NULL when the denominator is 0."""
    return sums["met"] * 100.0 / func.nullif(sl_denominator_expr(method, sums), 0)


def sl_percent(method: str, met: float, answered: float, offered: float, short: float) -> Optional[float]:
    """Python version for values already aggregated. None when there is nothing to divide by."""
    if method == SL_OFFERED:
        den = offered
    elif method == SL_OFFERED_MINUS_SHORT:
        den = offered - short
    else:
        den = answered
    if not den or den <= 0:
        return None
    return float(met) * 100.0 / float(den)


def sl_all_methods(met: float, answered: float, offered: float, short: float) -> dict[str, Optional[float]]:
    return {m: sl_percent(m, met, answered, offered, short) for m in SL_METHODS}
