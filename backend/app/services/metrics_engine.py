from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import decimal
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import Float, Integer, and_, cast, case, func, literal, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Campaign, Disposition, Interaction, MetricsCache, Queue, Tenant, User as UserModel
from app.services.bu_access_service import BUAccessService


@dataclass(frozen=True)
class MetricFilters:
    date_from: datetime
    date_to: datetime
    agent_ids: List[str] | None = None
    queue_ids: List[str] | None = None
    channels: List[str] | None = None
    connector_ids: List[str] | None = None
    teams: List[str] | None = None
    campaign_ids: List[str] | None = None
    direction: str | None = None
    group_by: str | None = None  # agent|queue|channel|team (series) or hour|day|week (legacy interval)
    trend_interval: str | None = None  # hour|day|week|30min time bucket for trend metrics


JsonDict = Dict[str, Any]


def interaction_handle_seconds():
    """Talk + hold + wrap — canonical handle time for AHT metrics."""
    return (
        func.coalesce(Interaction.talk_time_seconds, 0)
        + func.coalesce(Interaction.hold_time_seconds, 0)
        + func.coalesce(Interaction.wrap_time_seconds, 0)
    )


_TIME_TREND_INTERVALS = frozenset({"hour", "day", "week", "30min"})
_SERIES_GROUP_BYS = frozenset({"queue", "agent", "channel", "team"})
_LIST_PAYLOAD_METRICS = frozenset(
    {"disposition_distribution", "disposition_by_agent", "disposition_by_queue", "top_dispositions"}
)
_OUTBOUND_METRICS = frozenset(
    {
        "total_dials",
        "contacts_reached",
        "contact_rate",
        "right_party_contacts",
        "right_party_contact_rate",
        "outbound_voicemail_rate",
        "outbound_no_answer_rate",
        "list_penetration",
        "conversion_rate",
        "callbacks_set",
        "dials_per_hour",
        "avg_outbound_handle_time",
    }
)


class MetricsEngine:
    CACHE_TTL_SECONDS = 300
    RATE_DECIMALS = 6

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._bu = BUAccessService()

    def _round_rate(self, value: float) -> float:
        q = decimal.Decimal(str(value)).quantize(decimal.Decimal(f"1e-{self.RATE_DECIMALS}"))
        return float(q)

    def _dimensions_for_cache(self, metric_name: str, filters: MetricFilters) -> JsonDict:
        def _sorted_or_none(values):
            if values is None:
                return None
            return sorted(values)

        return {
            "metric_name": metric_name,
            "date_from": filters.date_from.isoformat(),
            "date_to": filters.date_to.isoformat(),
            "agent_ids": _sorted_or_none(filters.agent_ids),
            "queue_ids": _sorted_or_none(filters.queue_ids),
            "channels": _sorted_or_none(filters.channels),
            "connector_ids": _sorted_or_none(filters.connector_ids),
            "teams": _sorted_or_none(filters.teams),
            "campaign_ids": _sorted_or_none(filters.campaign_ids),
            "direction": filters.direction,
            "group_by": filters.group_by,
            "trend_interval": filters.trend_interval,
        }

    def _bu_scope_for_cache(self, user: UserModel | None) -> JsonDict:
        if user is None:
            return {"bu_mode": "none", "bu_ids": None}
        if self._bu.is_unrestricted(user):
            return {"bu_mode": "unrestricted", "bu_ids": []}
        ids = [str(x) for x in self._bu.get_user_bu_ids(user)]
        ids.sort()
        return {"bu_mode": "restricted", "bu_ids": ids}

    async def _tenant_short_abandon_seconds(self, tenant_id: uuid.UUID) -> int:
        row = await self.session.execute(select(Tenant.settings).where(Tenant.tenant_id == tenant_id))
        settings = row.scalar_one_or_none() or {}
        if not isinstance(settings, dict):
            return 10
        return int(settings.get("short_abandon_seconds") or 10)

    async def _apply_bu(self, stmt, user: UserModel | None, model) -> Any:
        if user is None:
            return stmt
        return await self._bu.apply_bu_filter(stmt, user, model, self.session)

    async def _apply_bu_multi(self, stmt, user: UserModel | None, models: list[Any]) -> Any:
        if user is None:
            return stmt
        for m in models:
            stmt = await self._bu.apply_bu_filter(stmt, user, m, self.session)
        return stmt

    async def _get_cached_numeric(self, metric_name: str, tenant_id: uuid.UUID, dimensions: JsonDict) -> Optional[float]:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=self.CACHE_TTL_SECONDS)
        dimensions_match = MetricsCache.dimensions == cast(dimensions, JSONB)
        if self.session.bind.dialect.name != "postgresql":
            dimensions_match = MetricsCache.dimensions == dimensions
        stmt = (
            select(MetricsCache.value)
            .where(
                MetricsCache.tenant_id == tenant_id,
                MetricsCache.metric_key == metric_name,
                dimensions_match,
                MetricsCache.computed_at >= cutoff,
            )
            .order_by(MetricsCache.computed_at.desc())
            .limit(1)
        )
        row = await self.session.execute(stmt)
        return row.scalar_one_or_none()

    async def _set_cached_numeric(self, metric_name: str, tenant_id: uuid.UUID, dimensions: JsonDict, value: float) -> None:
        table = MetricsCache.__table__
        data = {"tenant_id": tenant_id, "metric_key": metric_name, "dimensions": dimensions, "value": float(value)}
        dialect = self.session.bind.dialect.name
        if dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert

            stmt = pg_insert(table).values(**data)
            stmt = stmt.on_conflict_do_update(
                index_elements=["tenant_id", "metric_key", "dimensions"],
                set_={"value": float(value), "computed_at": func.now()},
            )
        else:
            from sqlalchemy.dialects.sqlite import insert as sqlite_insert

            stmt = sqlite_insert(table).values(**data)
            stmt = stmt.on_conflict_do_update(
                index_elements=["tenant_id", "metric_key", "dimensions"],
                set_={"value": float(value), "computed_at": func.now()},
            )
        await self.session.execute(stmt)

    async def _get_cached_payload(
        self, metric_name: str, tenant_id: uuid.UUID, dimensions: JsonDict
    ) -> Optional[Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=self.CACHE_TTL_SECONDS)
        stmt = (
            select(MetricsCache.dimensions)
            .where(
                MetricsCache.tenant_id == tenant_id,
                MetricsCache.metric_key == metric_name,
                MetricsCache.computed_at >= cutoff,
            )
            .order_by(MetricsCache.computed_at.desc())
        )
        rows = (await self.session.execute(stmt)).scalars().all()
        for dims in rows:
            if not isinstance(dims, dict):
                continue
            stored = {k: v for k, v in dims.items() if k != "_payload"}
            if stored == dimensions:
                return dims.get("_payload")
        return None

    async def _set_cached_payload(
        self, metric_name: str, tenant_id: uuid.UUID, dimensions: JsonDict, payload: Any
    ) -> None:
        stored_dims = {**dimensions, "_payload": payload}
        await self._set_cached_numeric(metric_name, tenant_id, stored_dims, float(len(payload) if isinstance(payload, list) else 1))

    def _disposition_distribution_rows(
        self, rows: List[Any], include_category: bool = True
    ) -> List[JsonDict]:
        total = sum(int(r.count) for r in rows) or 1
        out: List[JsonDict] = []
        for row in rows:
            item: JsonDict = {
                "disposition_name": str(row.disposition_name),
                "count": int(row.count),
                "pct": round(int(row.count) / total * 100.0, 1),
            }
            if include_category and hasattr(row, "category"):
                item["category"] = row.category
            out.append(item)
        return out

    def _interaction_predicates(self, tenant_id: uuid.UUID, filters: MetricFilters) -> List[Any]:
        preds: List[Any] = [
            Interaction.tenant_id == tenant_id,
            Interaction.started_at >= filters.date_from,
            Interaction.started_at < filters.date_to,
        ]
        if filters.agent_ids:
            preds.append(Interaction.agent_id.in_(filters.agent_ids))
        if filters.queue_ids:
            preds.append(Interaction.queue_id.in_(filters.queue_ids))
        if filters.channels:
            preds.append(Interaction.channel.in_(filters.channels))
        if filters.connector_ids:
            preds.append(Interaction.connector_id.in_([uuid.UUID(c) for c in filters.connector_ids]))
        if filters.teams:
            preds.append(Interaction.team_id.in_(filters.teams))
        if filters.campaign_ids:
            preds.append(Interaction.campaign_id.in_([uuid.UUID(c) for c in filters.campaign_ids]))
        if filters.direction:
            preds.append(Interaction.direction == filters.direction)
        return preds

    def _outbound_predicates(self, tenant_id: uuid.UUID, filters: MetricFilters) -> List[Any]:
        return [*self._interaction_predicates(tenant_id, filters), Interaction.direction == "outbound"]

    async def _outbound_count(
        self, preds: List[Any], user: UserModel | None, *extra: Any
    ) -> int:
        stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds, *extra)
        if user is not None:
            stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
        return int(await self._scalar(stmt))

    async def _disposition_names_for_category(self, tenant_id: uuid.UUID, category: str) -> List[str]:
        stmt = select(Disposition.name).where(
            Disposition.tenant_id == tenant_id,
            Disposition.category == category,
            Disposition.is_active.is_(True),
        )
        return list((await self.session.execute(stmt)).scalars().all())

    def _completed_predicates(self, predicates: List[Any]) -> List[Any]:
        return [*predicates, Interaction.abandoned.is_(False), Interaction.ended_at.is_not(None)]

    def _queue_join_condition(self) -> Any:
        return (
            (Interaction.tenant_id == Queue.tenant_id)
            & (Interaction.queue_id == Queue.external_id)
            & (Interaction.connector_id == Queue.connector_id)
        )

    def _resolve_trend_interval(self, filters: MetricFilters) -> str:
        if filters.trend_interval:
            interval = filters.trend_interval.lower()
            if interval in _TIME_TREND_INTERVALS:
                return interval
        legacy = (filters.group_by or "hour").lower()
        if legacy in _TIME_TREND_INTERVALS:
            return legacy
        return "hour"

    def _resolve_series_group_by(self, filters: MetricFilters) -> str | None:
        dimension = (filters.group_by or "").lower()
        if dimension in _SERIES_GROUP_BYS:
            return dimension
        return None

    def _bucket_expression(self, interval: str) -> Any:
        interval = (interval or "hour").lower()
        dialect = self.session.bind.dialect.name
        if dialect == "postgresql":
            if interval == "30min":
                minute = cast(func.extract("minute", Interaction.started_at), Integer)
                half_hour_slot = cast(minute / 30, Integer)
                offset_mins = half_hour_slot * 30
                return func.date_trunc("hour", Interaction.started_at) + func.make_interval(
                    0,
                    0,
                    0,
                    0,
                    0,
                    offset_mins,
                    0,
                )
            if interval == "hour":
                return func.date_trunc("hour", Interaction.started_at)
            if interval == "day":
                return func.date_trunc("day", Interaction.started_at)
            return func.date_trunc("week", Interaction.started_at)

        # SQLite fallback for unit tests.
        if interval in ("30min", "hour"):
            return func.strftime("%Y-%m-%dT%H:00:00", Interaction.started_at)
        if interval == "day":
            return func.strftime("%Y-%m-%d", Interaction.started_at)
        return func.strftime("%G-W%V", Interaction.started_at)

    async def _volume_trend_grouped_by_queue(
        self,
        filters: MetricFilters,
        preds: List[Any],
        user: UserModel | None,
        interval: str,
    ) -> JsonDict:
        bucket = self._bucket_expression(interval)
        series_label = func.coalesce(Interaction.queue_name, Interaction.queue_id, literal("Unknown"))
        stmt = (
            select(
                bucket.label("bucket"),
                Interaction.queue_id.label("queue_id"),
                series_label.label("series"),
                func.count(literal(1)).label("value"),
            )
            .where(*preds)
            .group_by(bucket, Interaction.queue_id, series_label)
            .order_by(bucket, series_label)
        )
        stmt = await self._apply_bu(stmt, user, Interaction)
        rows = (await self.session.execute(stmt)).all()
        buckets: List[JsonDict] = []
        for bucket_ts, _queue_id, series, value in rows:
            ts = bucket_ts
            if isinstance(ts, datetime):
                key = ts.isoformat()
            else:
                key = str(ts)
            buckets.append({"key": key, "value": int(value), "series": str(series or "Unknown")})
        return {
            "interval": interval,
            "grouped": True,
            "group_by": "queue",
            "buckets": buckets,
        }

    def _heatmap_cols(self) -> Tuple[Any, Any]:
        dialect = self.session.bind.dialect.name
        if dialect == "postgresql":
            hour_col = cast(func.extract("hour", Interaction.started_at), Integer)
            dow_col = cast(func.extract("dow", Interaction.started_at), Integer)  # 0..6
            return dow_col, hour_col

        hour_col = cast(func.strftime("%H", Interaction.started_at), Integer)
        dow_col = cast(func.strftime("%w", Interaction.started_at), Integer)  # 0..6
        return dow_col, hour_col

    async def compute(
        self,
        metric_name: str,
        tenant_id: uuid.UUID,
        filters: MetricFilters,
        *,
        user: UserModel | None = None,
    ) -> float | dict:
        dimensions = {**self._dimensions_for_cache(metric_name, filters), **self._bu_scope_for_cache(user)}
        if metric_name in _LIST_PAYLOAD_METRICS:
            cached_payload = await self._get_cached_payload(metric_name, tenant_id, dimensions)
            if cached_payload is not None:
                return cached_payload
            result = await self._compute_uncached(metric_name, tenant_id, filters, user=user)
            if isinstance(result, list):
                await self._set_cached_payload(metric_name, tenant_id, dimensions, result)
            return result

        cached = await self._get_cached_numeric(metric_name, tenant_id, dimensions)
        if cached is not None:
            return cached

        result = await self._compute_uncached(metric_name, tenant_id, filters, user=user)
        if result is None:
            return None
        if isinstance(result, (float, int)):
            await self._set_cached_numeric(metric_name, tenant_id, dimensions, float(result))
            return float(result)
        return result

    async def _scalar(self, stmt) -> Any:
        return (await self.session.execute(stmt)).scalar_one()

    async def _scalar_one_or_none(self, stmt) -> Any:
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def _compute_uncached(
        self,
        metric_name: str,
        tenant_id: uuid.UUID,
        filters: MetricFilters,
        *,
        user: UserModel | None = None,
    ) -> float | dict:
        preds = self._interaction_predicates(tenant_id, filters)
        base_stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds)
        if user is not None:
            base_stmt = await self._bu.apply_bu_filter(base_stmt, user, Interaction, self.session)
        total_interactions = await self._scalar(base_stmt)

        abandoned_stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds, Interaction.abandoned.is_(True))
        if user is not None:
            abandoned_stmt = await self._bu.apply_bu_filter(abandoned_stmt, user, Interaction, self.session)
        abandoned_count = await self._scalar(abandoned_stmt)

        completed_preds = self._completed_predicates(preds)
        completed_stmt = select(func.count(literal(1))).select_from(Interaction).where(*completed_preds)
        if user is not None:
            completed_stmt = await self._bu.apply_bu_filter(completed_stmt, user, Interaction, self.session)
        completed_count = await self._scalar(completed_stmt)

        answered_stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds, Interaction.answered_at.is_not(None))
        voicemail_stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds, Interaction.voicemail.is_(True))
        repeat_stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds, Interaction.repeat_contact.is_(True))
        transferred_stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds, Interaction.transferred.is_(True))
        if user is not None:
            answered_stmt = await self._bu.apply_bu_filter(answered_stmt, user, Interaction, self.session)
            voicemail_stmt = await self._bu.apply_bu_filter(voicemail_stmt, user, Interaction, self.session)
            repeat_stmt = await self._bu.apply_bu_filter(repeat_stmt, user, Interaction, self.session)
            transferred_stmt = await self._bu.apply_bu_filter(transferred_stmt, user, Interaction, self.session)
        answered_count = await self._scalar(answered_stmt)
        voicemail_count = await self._scalar(voicemail_stmt)
        repeat_contact_count = await self._scalar(repeat_stmt)
        transferred_count = await self._scalar(transferred_stmt)

        if metric_name == "total_interactions":
            return float(total_interactions)

        if metric_name == "inbound_count":
            stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds, Interaction.direction == "inbound")
            if user is not None:
                stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
            inbound = await self._scalar(stmt)
            return float(inbound)

        if metric_name == "outbound_count":
            stmt = select(func.count(literal(1))).select_from(Interaction).where(*preds, Interaction.direction == "outbound")
            if user is not None:
                stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
            outbound = await self._scalar(stmt)
            return float(outbound)

        if metric_name in _OUTBOUND_METRICS:
            outbound_preds = self._outbound_predicates(tenant_id, filters)

            if metric_name == "total_dials":
                return float(await self._outbound_count(outbound_preds, user))

            if metric_name == "contacts_reached":
                return float(
                    await self._outbound_count(outbound_preds, user, Interaction.answered_at.is_not(None))
                )

            if metric_name == "contact_rate":
                total_dials = await self._outbound_count(outbound_preds, user)
                if total_dials == 0:
                    return 0.0
                contacts = await self._outbound_count(outbound_preds, user, Interaction.answered_at.is_not(None))
                return self._round_rate(float(contacts) / float(total_dials) * 100.0)

            if metric_name == "right_party_contacts":
                return float(
                    await self._outbound_count(outbound_preds, user, Interaction.right_party_contact.is_(True))
                )

            if metric_name == "right_party_contact_rate":
                contacts = await self._outbound_count(outbound_preds, user, Interaction.answered_at.is_not(None))
                if contacts == 0:
                    return 0.0
                rpc = await self._outbound_count(outbound_preds, user, Interaction.right_party_contact.is_(True))
                return self._round_rate(float(rpc) / float(contacts) * 100.0)

            if metric_name == "outbound_voicemail_rate":
                total_dials = await self._outbound_count(outbound_preds, user)
                if total_dials == 0:
                    return 0.0
                vm = await self._outbound_count(outbound_preds, user, Interaction.voicemail.is_(True))
                return self._round_rate(float(vm) / float(total_dials) * 100.0)

            if metric_name == "outbound_no_answer_rate":
                total_dials = await self._outbound_count(outbound_preds, user)
                if total_dials == 0:
                    return 0.0
                no_answer = await self._outbound_count(outbound_preds, user, Interaction.abandoned.is_(True))
                return self._round_rate(float(no_answer) / float(total_dials) * 100.0)

            if metric_name == "list_penetration":
                if not filters.campaign_ids or len(filters.campaign_ids) != 1:
                    return None
                campaign_id = uuid.UUID(filters.campaign_ids[0])
                contacts = await self._outbound_count(outbound_preds, user, Interaction.answered_at.is_not(None))
                target_stmt = select(Campaign.target_list_size).where(
                    Campaign.tenant_id == tenant_id,
                    Campaign.campaign_id == campaign_id,
                )
                target_size = await self._scalar_one_or_none(target_stmt)
                if not target_size:
                    return None
                return self._round_rate(float(contacts) / float(target_size) * 100.0)

            if metric_name == "conversion_rate":
                conversion_names = await self._disposition_names_for_category(tenant_id, "conversion")
                if not conversion_names:
                    return None
                rpc = await self._outbound_count(outbound_preds, user, Interaction.right_party_contact.is_(True))
                if rpc == 0:
                    return 0.0
                converted = await self._outbound_count(
                    outbound_preds,
                    user,
                    Interaction.disposition_name.in_(conversion_names),
                )
                return self._round_rate(float(converted) / float(rpc) * 100.0)

            if metric_name == "callbacks_set":
                callback_names = await self._disposition_names_for_category(tenant_id, "callback")
                if not callback_names:
                    return 0.0
                return float(
                    await self._outbound_count(
                        outbound_preds,
                        user,
                        Interaction.disposition_name.in_(callback_names),
                    )
                )

            if metric_name == "dials_per_hour":
                total_dials = await self._outbound_count(outbound_preds, user)
                hours = (filters.date_to - filters.date_from).total_seconds() / 3600.0
                if hours <= 0:
                    return 0.0
                return self._round_rate(float(total_dials) / hours)

            if metric_name == "avg_outbound_handle_time":
                handle_seconds = (
                    func.coalesce(Interaction.talk_time_seconds, 0)
                    + func.coalesce(Interaction.hold_time_seconds, 0)
                    + func.coalesce(Interaction.wrap_time_seconds, 0)
                )
                stmt = (
                    select(func.avg(handle_seconds.cast(Float)))
                    .select_from(Interaction)
                    .where(
                        *self._completed_predicates(outbound_preds),
                        handle_seconds > 0,
                    )
                )
                if user is not None:
                    stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
                avg_val = await self._scalar_one_or_none(stmt)
                return float(avg_val or 0.0)

        if metric_name == "completed_count":
            return float(completed_count)

        if metric_name == "abandoned_count":
            return float(abandoned_count)

        if metric_name == "abandon_rate":
            if total_interactions == 0:
                return 0.0
            return self._round_rate(float(abandoned_count) / float(total_interactions) * 100.0)

        if metric_name == "transfer_count":
            return float(transferred_count)

        if metric_name == "transfer_rate":
            if completed_count == 0:
                return 0.0
            return self._round_rate(float(transferred_count) / float(completed_count) * 100.0)

        if metric_name == "voicemail_count":
            return float(voicemail_count)

        if metric_name == "voicemail_rate":
            if total_interactions == 0:
                return 0.0
            return self._round_rate(float(voicemail_count) / float(total_interactions) * 100.0)

        if metric_name == "unanswered_count":
            stmt = select(func.count(literal(1))).select_from(Interaction).where(
                *preds,
                Interaction.direction == "inbound",
                Interaction.answered_at.is_(None),
            )
            if user is not None:
                stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
            return float(await self._scalar(stmt))

        if metric_name == "repeat_contact_count":
            return float(repeat_contact_count)

        if metric_name == "repeat_contact_rate":
            if total_interactions == 0:
                return 0.0
            return self._round_rate(float(repeat_contact_count) / float(total_interactions) * 100.0)

        short_abandon_threshold = await self._tenant_short_abandon_seconds(tenant_id)
        short_abandon_cond = and_(
            Interaction.abandoned.is_(True),
            Interaction.queue_time_seconds.isnot(None),
            Interaction.queue_time_seconds <= short_abandon_threshold,
        )
        true_abandon_cond = and_(
            Interaction.abandoned.is_(True),
            Interaction.queue_time_seconds.isnot(None),
            Interaction.queue_time_seconds > short_abandon_threshold,
        )

        if metric_name == "short_abandoned_count":
            stmt = select(func.count(literal(1))).where(*preds, short_abandon_cond)
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        if metric_name == "true_abandoned_count":
            stmt = select(func.count(literal(1))).where(*preds, true_abandon_cond)
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        if metric_name == "true_abandon_rate":
            short_stmt = select(func.count(literal(1))).where(*preds, short_abandon_cond)
            true_stmt = select(func.count(literal(1))).where(*preds, true_abandon_cond)
            short_stmt = await self._apply_bu(short_stmt, user, Interaction)
            true_stmt = await self._apply_bu(true_stmt, user, Interaction)
            short_count = int(await self._scalar(short_stmt))
            true_count = int(await self._scalar(true_stmt))
            denominator = max(total_interactions - short_count, 0)
            if denominator == 0:
                return 0.0
            return self._round_rate(float(true_count) / float(denominator) * 100.0)

        if metric_name == "max_abandon_wait":
            stmt = select(func.max(Interaction.queue_time_seconds)).where(*preds, true_abandon_cond)
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "unique_agent_count":
            stmt = select(func.count(func.distinct(Interaction.agent_id))).where(*preds, Interaction.agent_id.isnot(None))
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        if metric_name == "avg_interactions_per_agent":
            unique_stmt = select(func.count(func.distinct(Interaction.agent_id))).where(*preds, Interaction.agent_id.isnot(None))
            unique_stmt = await self._apply_bu(unique_stmt, user, Interaction)
            unique_agents = int(await self._scalar(unique_stmt))
            if unique_agents == 0:
                return 0.0
            return self._round_rate(float(total_interactions) / float(unique_agents))

        if metric_name in ("voice_count", "chat_count", "email_count", "sms_count"):
            channel = metric_name.replace("_count", "")
            stmt = select(func.count(literal(1))).where(*preds, Interaction.channel == channel)
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        if metric_name == "channel_distribution":
            stmt = (
                select(Interaction.channel.label("channel"), func.count(literal(1)).label("count"))
                .where(*preds, Interaction.channel.isnot(None))
                .group_by(Interaction.channel)
                .order_by(func.count(literal(1)).desc())
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            return [
                {"label": str(row.channel or "Unknown").title(), "value": int(row.count)}
                for row in rows
            ]

        if metric_name == "csat_response_count":
            stmt = select(func.count(literal(1))).where(*preds, Interaction.csat_score.isnot(None))
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        if metric_name == "nps_response_count":
            stmt = select(func.count(literal(1))).where(*preds, Interaction.nps_score.isnot(None))
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        # Time metrics — AHT = talk + hold + wrap on completed (ended) interactions only
        if metric_name == "avg_handle_time":
            handle_seconds = interaction_handle_seconds()
            stmt = select(func.avg(handle_seconds.cast(Float))).where(
                *completed_preds,
                handle_seconds > 0,
            )
            if user is not None:
                stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "avg_talk_time":
            stmt = (
                select(func.avg(Interaction.talk_time_seconds.cast(Float)))
                .where(*preds, Interaction.abandoned.is_(False), Interaction.talk_time_seconds > 0)
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "avg_hold_time":
            stmt = select(func.avg(Interaction.hold_time_seconds.cast(Float))).where(
                *preds, Interaction.hold_time_seconds > 0
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "avg_wrap_time":
            stmt = select(func.avg(Interaction.wrap_time_seconds.cast(Float))).where(
                *preds, Interaction.wrap_time_seconds > 0
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "avg_queue_time":
            stmt = select(func.avg(Interaction.queue_time_seconds.cast(Float))).where(
                *preds, Interaction.abandoned.is_(False), Interaction.queue_time_seconds.is_not(None)
            )
            if user is not None:
                stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "avg_speed_of_answer":
            stmt = select(func.avg(Interaction.queue_time_seconds.cast(Float))).where(
                *preds, Interaction.answered_at.is_not(None), Interaction.queue_time_seconds.is_not(None)
            )
            if user is not None:
                stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "avg_ring_time":
            stmt = select(func.avg(Interaction.ring_time_seconds.cast(Float))).where(
                *preds, Interaction.ring_time_seconds > 0
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "longest_wait_time":
            stmt = select(func.max(Interaction.queue_time_seconds)).where(
                *preds, Interaction.queue_time_seconds.is_not(None)
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "handle_time_distribution":
            handle_seconds = interaction_handle_seconds()
            bucket = case(
                (handle_seconds < 120, literal("<2m")),
                (handle_seconds < 300, literal("2-5m")),
                (handle_seconds < 600, literal("5-10m")),
                (handle_seconds < 1200, literal("10-20m")),
                else_=literal(">20m"),
            )
            stmt = select(bucket.label("bucket"), func.count(literal(1)).label("value")).where(
                *completed_preds,
                handle_seconds > 0,
            ).group_by(bucket)
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            dist = {str(k): int(v) for k, v in rows}
            return {"buckets": ["<2m", "2-5m", "5-10m", "10-20m", ">20m"], "values": [dist.get(b, 0) for b in ["<2m", "2-5m", "5-10m", "10-20m", ">20m"]]}

        # Queue / SLA metrics
        if metric_name == "calls_offered":
            stmt = select(func.count(literal(1))).select_from(Interaction).where(
                *preds, Interaction.direction == "inbound"
            )
            if user is not None:
                stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
            return float(await self._scalar(stmt))

        if metric_name == "calls_answered":
            return float(answered_count)

        if metric_name == "answer_rate":
            if total_interactions == 0:
                return 0.0
            return self._round_rate(float(answered_count) / float(total_interactions) * 100.0)

        queue_join = self._queue_join_condition()

        if metric_name in ("sla_met_count", "sla_breached_count", "service_level", "sla_compliance", "sla_trend"):
            # SLA metrics use queue_time_seconds vs per-queue sla_target_seconds; consider answered interactions only.
            sla_scope = [*preds, Interaction.answered_at.is_not(None), Interaction.queue_time_seconds.is_not(None)]

        if metric_name == "sla_met_count":
            stmt = (
                select(func.count(literal(1)))
                .select_from(Interaction)
                .join(Queue, queue_join)
                .where(*sla_scope, Interaction.queue_time_seconds <= Queue.sla_target_seconds)
            )
            stmt = await self._apply_bu_multi(stmt, user, [Queue, Interaction])
            met = await self._scalar(stmt)
            return float(met)

        if metric_name == "sla_breached_count":
            stmt = (
                select(func.count(literal(1)))
                .select_from(Interaction)
                .join(Queue, queue_join)
                .where(*sla_scope, Interaction.queue_time_seconds > Queue.sla_target_seconds)
            )
            stmt = await self._apply_bu_multi(stmt, user, [Queue, Interaction])
            breached = await self._scalar(stmt)
            return float(breached)

        if metric_name == "service_level" or metric_name == "sla_compliance":
            if answered_count == 0:
                return 0.0
            stmt = (
                select(func.count(literal(1)))
                .select_from(Interaction)
                .join(Queue, queue_join)
                .where(*sla_scope, Interaction.queue_time_seconds <= Queue.sla_target_seconds)
            )
            if user is not None:
                # SLA touches queues too; filter queues by BU and interactions by agent-BU.
                stmt = await self._bu.apply_bu_filter(stmt, user, Queue, self.session)
                stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
            met = await self._scalar(stmt)
            return self._round_rate(float(met) / float(answered_count) * 100.0)

        if metric_name == "throughput_per_hour":
            # completed_count / hours_in_range
            delta = filters.date_to - filters.date_from
            hours = delta.total_seconds() / 3600.0
            if hours <= 0:
                return 0.0
            return float(completed_count) / float(hours)

        # Agent metrics
        if metric_name == "agent_occupancy" or metric_name == "contacts_per_hour":
            # occupancy = sum(talk+hold+wrap) / sum(shift_duration) *100
            # shift_duration approximated per agent from first to last call.
            # We only consider completed calls.
            completed_only = [*preds, Interaction.abandoned.is_(False), Interaction.ended_at.is_not(None)]
            # Agent shift: first/last started_at per agent_id
            agent_col = Interaction.agent_id
            if self.session.bind.dialect.name == "sqlite":
                min_ts = func.min(Interaction.started_at)
                max_ts = func.max(Interaction.started_at)
                # seconds difference
                shift_seconds = (func.strftime("%s", max_ts) - func.strftime("%s", min_ts)).label("shift_seconds")
            else:
                min_ts = func.min(Interaction.started_at)
                max_ts = func.max(Interaction.started_at)
                shift_seconds = func.extract("epoch", max_ts - min_ts).label("shift_seconds")

            shift_subq = (
                select(agent_col.label("agent_id"), shift_seconds)
                .where(*completed_only)
                .group_by(agent_col)
            )
            shift_subq = (await self._apply_bu(shift_subq, user, Interaction)).subquery()

            duration_sum_subq = (
                select(
                    agent_col.label("agent_id"),
                    (
                        func.coalesce(func.sum(Interaction.talk_time_seconds), 0)
                        + func.coalesce(func.sum(Interaction.hold_time_seconds), 0)
                        + func.coalesce(func.sum(Interaction.wrap_time_seconds), 0)
                    ).label("work_seconds"),
                )
                .where(*completed_only)
                .group_by(agent_col)
            )
            duration_sum_subq = (await self._apply_bu(duration_sum_subq, user, Interaction)).subquery()

            joined = duration_sum_subq.join(shift_subq, duration_sum_subq.c.agent_id == shift_subq.c.agent_id)
            work_total = await self._scalar(select(func.coalesce(func.sum(duration_sum_subq.c.work_seconds), 0)).select_from(joined))
            shift_total = await self._scalar(select(func.coalesce(func.sum(shift_subq.c.shift_seconds), 0)).select_from(joined))
            if shift_total == 0:
                return 0.0

            if metric_name == "agent_occupancy":
                return self._round_rate(float(work_total) / float(shift_total) * 100.0)
            # contacts_per_hour
            # contacts per hour = completed_count / active_hours
            active_hours = float(shift_total) / 3600.0
            if active_hours == 0:
                return 0.0
            return float(completed_count) / float(active_hours)

        if metric_name == "escalation_rate":
            if completed_count == 0:
                return 0.0
            stmt = select(func.count(literal(1))).where(*completed_preds, Interaction.transfer_count > 1)
            stmt = await self._apply_bu(stmt, user, Interaction)
            escalations = await self._scalar(stmt)
            return self._round_rate(float(escalations) / float(completed_count) * 100.0)

        if metric_name == "fcr_rate" or metric_name == "agent_fcr_rate":
            if completed_count == 0:
                return 0.0
            stmt = select(func.count(literal(1))).where(*completed_preds, Interaction.fcr.is_(True))
            stmt = await self._apply_bu(stmt, user, Interaction)
            fcr_count = await self._scalar(stmt)
            return self._round_rate(float(fcr_count) / float(completed_count) * 100.0)

        if metric_name == "agent_csat_avg":
            stmt = select(func.avg(Interaction.csat_score)).where(*completed_preds, Interaction.csat_score.is_not(None))
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "agent_ranking":
            # Default ranking is by agent_csat_avg.
            stmt = (
                select(Interaction.agent_id, func.avg(Interaction.csat_score).label("avg_csat"))
                .where(*completed_preds, Interaction.csat_score.is_not(None))
                .group_by(Interaction.agent_id)
                .order_by(func.avg(Interaction.csat_score).desc())
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            agents = [{"agent_id": str(agent_id), "value": float(avg_csat)} for agent_id, avg_csat in rows]
            return {"rank_metric": "csat_avg", "agents": agents}

        # Customer experience
        if metric_name == "csat_avg":
            stmt = select(func.avg(Interaction.csat_score)).where(*preds, Interaction.csat_score.is_not(None))
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "csat_distribution":
            bucket = case(
                (Interaction.csat_score < 1.5, literal(1)),
                (Interaction.csat_score < 2.5, literal(2)),
                (Interaction.csat_score < 3.5, literal(3)),
                (Interaction.csat_score < 4.5, literal(4)),
                else_=literal(5),
            )
            stmt = (
                select(bucket.label("score_bucket"), func.count(literal(1)).label("value"))
                .where(*preds, Interaction.csat_score.is_not(None))
                .group_by(bucket)
                .order_by(bucket)
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            dist = {int(k): int(v) for k, v in rows}
            return {"scores": [1, 2, 3, 4, 5], "values": [dist.get(i, 0) for i in [1, 2, 3, 4, 5]]}

        if metric_name == "nps_avg":
            stmt = select(func.avg(Interaction.nps_score)).where(*preds, Interaction.nps_score.is_not(None))
            stmt = await self._apply_bu(stmt, user, Interaction)
            value = await self._scalar_one_or_none(stmt)
            return float(value or 0.0)

        if metric_name == "nps_score":
            responses_stmt = select(func.count(literal(1))).where(*preds, Interaction.nps_score.is_not(None))
            responses_stmt = await self._apply_bu(responses_stmt, user, Interaction)
            total_responses = await self._scalar(responses_stmt)
            if total_responses == 0:
                return 0.0
            promoters_stmt = select(func.count(literal(1))).where(*preds, Interaction.nps_score.is_not(None), Interaction.nps_score >= 9)
            detractors_stmt = select(func.count(literal(1))).where(*preds, Interaction.nps_score.is_not(None), Interaction.nps_score <= 6)
            promoters_stmt = await self._apply_bu(promoters_stmt, user, Interaction)
            detractors_stmt = await self._apply_bu(detractors_stmt, user, Interaction)
            promoters = await self._scalar(promoters_stmt)
            detractors = await self._scalar(detractors_stmt)
            value = (float(promoters) - float(detractors)) / float(total_responses) * 100.0
            return self._round_rate(value)

        if metric_name == "nps_promoters":
            stmt = select(func.count(literal(1))).where(
                *preds, Interaction.nps_score.is_not(None), Interaction.nps_score >= 9
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        if metric_name == "nps_passives":
            stmt = select(func.count(literal(1))).where(
                *preds,
                Interaction.nps_score.is_not(None),
                Interaction.nps_score >= 7,
                Interaction.nps_score <= 8,
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        if metric_name == "nps_detractors":
            stmt = select(func.count(literal(1))).where(
                *preds, Interaction.nps_score.is_not(None), Interaction.nps_score <= 6
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            return float(await self._scalar(stmt))

        if metric_name == "survey_response_rate":
            if completed_count == 0:
                return 0.0
            survey_stmt = select(func.count(literal(1))).where(
                *completed_preds, Interaction.csat_score.is_not(None)
            )
            survey_stmt = await self._apply_bu(survey_stmt, user, Interaction)
            responded = await self._scalar(survey_stmt)
            return self._round_rate(float(responded) / float(completed_count) * 100.0)

        # Time series metrics
        if metric_name in (
            "volume_trend",
            "aht_trend",
            "abandon_rate_trend",
            "sla_trend",
            "csat_trend",
            "fcr_trend",
            "repeat_contact_rate_trend",
        ):
            series_group_by = self._resolve_series_group_by(filters)
            interval = self._resolve_trend_interval(filters)
            if interval not in ("hour", "day", "week", "30min"):
                interval = "hour"
            bucket = self._bucket_expression(interval)

            if metric_name == "volume_trend":
                if series_group_by == "queue" and interval in ("30min", "hour", "day", "week"):
                    return await self._volume_trend_grouped_by_queue(filters, preds, user, interval)

                ungrouped_interval = interval if interval in ("hour", "day", "week") else "hour"
                ungrouped_bucket = self._bucket_expression(ungrouped_interval)
                stmt = (
                    select(ungrouped_bucket.label("bucket"), func.count(literal(1)).label("value"))
                    .where(*preds)
                    .group_by(ungrouped_bucket)
                    .order_by(ungrouped_bucket)
                )
                if user is not None:
                    stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
                rows = (await self.session.execute(stmt)).all()
                return {
                    "interval": ungrouped_interval,
                    "buckets": [{"key": str(k), "value": int(v)} for k, v in rows],
                }

            if metric_name == "aht_trend":
                handle_seconds = interaction_handle_seconds()
                stmt = (
                    select(bucket.label("bucket"), func.avg(handle_seconds.cast(Float)).label("value"))
                    .where(*completed_preds, handle_seconds > 0)
                    .group_by(bucket)
                    .order_by(bucket)
                )
                stmt = await self._apply_bu(stmt, user, Interaction)
                rows = (await self.session.execute(stmt)).all()
                return {"interval": interval, "buckets": [{"key": str(k), "value": float(v or 0.0)} for k, v in rows]}

            if metric_name == "abandon_rate_trend":
                total_b_stmt = select(bucket.label("bucket"), func.count(literal(1)).label("total")).where(*preds).group_by(bucket)
                abandoned_b_stmt = select(bucket.label("bucket"), func.count(literal(1)).label("abandoned")).where(*preds, Interaction.abandoned.is_(True)).group_by(bucket)
                total_b_stmt = await self._apply_bu(total_b_stmt, user, Interaction)
                abandoned_b_stmt = await self._apply_bu(abandoned_b_stmt, user, Interaction)
                total_b = total_b_stmt.subquery()
                abandoned_b = abandoned_b_stmt.subquery()
                join_stmt = select(total_b.c.bucket, (cast(abandoned_b.c.abandoned, Float) / cast(total_b.c.total, Float) * 100.0).label("value")).select_from(total_b.outerjoin(abandoned_b, abandoned_b.c.bucket == total_b.c.bucket)).order_by(total_b.c.bucket)
                rows = (await self.session.execute(join_stmt)).all()
                return {"interval": interval, "buckets": [{"key": str(k), "value": self._round_rate(float(v or 0.0))} for k, v in rows]}

            if metric_name == "sla_trend":
                if answered_count == 0:
                    # Still return buckets; empty.
                    return {"interval": interval, "buckets": []}
                answered_scope = [*preds, Interaction.answered_at.is_not(None), Interaction.queue_time_seconds.is_not(None)]
                sla_met_bucket = (
                    select(
                        bucket.label("bucket"),
                        func.count(literal(1)).label("met"),
                        func.count(literal(1)).label("answered"),
                    )
                    .select_from(Interaction)
                    .join(Queue, self._queue_join_condition())
                    .where(*answered_scope)
                    .group_by(bucket)
                    .subquery()
                )
                # Count met separately because CASE depends on SLA target.
                met_stmt = (
                    select(bucket.label("bucket"), func.count(literal(1)).label("met"))
                    .select_from(Interaction)
                    .join(Queue, self._queue_join_condition())
                    .where(*answered_scope, Interaction.queue_time_seconds <= Queue.sla_target_seconds)
                    .group_by(bucket)
                )
                met_stmt = await self._apply_bu_multi(met_stmt, user, [Queue, Interaction])
                met_stmt = met_stmt.subquery()
                answered_stmt = (
                    select(bucket.label("bucket"), func.count(literal(1)).label("answered"))
                    .select_from(Interaction)
                    .join(Queue, self._queue_join_condition())
                    .where(*answered_scope)
                    .group_by(bucket)
                )
                answered_stmt = await self._apply_bu_multi(answered_stmt, user, [Queue, Interaction])
                answered_stmt = answered_stmt.subquery()
                join_stmt = (
                    select(
                        answered_stmt.c.bucket,
                        (cast(met_stmt.c.met, Float) / cast(answered_stmt.c.answered, Float) * 100.0).label("value"),
                    )
                    .select_from(answered_stmt.outerjoin(met_stmt, met_stmt.c.bucket == answered_stmt.c.bucket))
                    .order_by(answered_stmt.c.bucket)
                )
                rows = (await self.session.execute(join_stmt)).all()
                return {"interval": interval, "buckets": [{"key": str(k), "value": self._round_rate(float(v or 0.0))} for k, v in rows]}

            if metric_name == "fcr_trend":
                total_b_stmt = select(bucket.label("bucket"), func.count(literal(1)).label("total")).where(*completed_preds).group_by(bucket)
                fcr_b_stmt = select(bucket.label("bucket"), func.count(literal(1)).label("fcr")).where(*completed_preds, Interaction.fcr.is_(True)).group_by(bucket)
                total_b_stmt = await self._apply_bu(total_b_stmt, user, Interaction)
                fcr_b_stmt = await self._apply_bu(fcr_b_stmt, user, Interaction)
                total_b = total_b_stmt.subquery()
                fcr_b = fcr_b_stmt.subquery()
                join_stmt = (
                    select(total_b.c.bucket, (cast(fcr_b.c.fcr, Float) / cast(total_b.c.total, Float) * 100.0).label("value"))
                    .select_from(total_b.outerjoin(fcr_b, fcr_b.c.bucket == total_b.c.bucket))
                    .order_by(total_b.c.bucket)
                )
                rows = (await self.session.execute(join_stmt)).all()
                return {"interval": interval, "buckets": [{"key": str(k), "value": self._round_rate(float(v or 0.0))} for k, v in rows]}

            if metric_name == "repeat_contact_rate_trend":
                total_b_stmt = select(bucket.label("bucket"), func.count(literal(1)).label("total")).where(*preds).group_by(bucket)
                repeat_b_stmt = (
                    select(bucket.label("bucket"), func.count(literal(1)).label("repeat_count"))
                    .where(*preds, Interaction.repeat_contact.is_(True))
                    .group_by(bucket)
                )
                total_b_stmt = await self._apply_bu(total_b_stmt, user, Interaction)
                repeat_b_stmt = await self._apply_bu(repeat_b_stmt, user, Interaction)
                total_b = total_b_stmt.subquery()
                repeat_b = repeat_b_stmt.subquery()
                join_stmt = (
                    select(
                        total_b.c.bucket,
                        (cast(repeat_b.c.repeat_count, Float) / cast(total_b.c.total, Float) * 100.0).label("value"),
                    )
                    .select_from(total_b.outerjoin(repeat_b, repeat_b.c.bucket == total_b.c.bucket))
                    .order_by(total_b.c.bucket)
                )
                rows = (await self.session.execute(join_stmt)).all()
                return {"interval": interval, "buckets": [{"key": str(k), "value": self._round_rate(float(v or 0.0))} for k, v in rows]}

            # csat_trend
            stmt = (
                select(bucket.label("bucket"), func.avg(Interaction.csat_score).label("value"))
                .where(*preds, Interaction.csat_score.is_not(None))
                .group_by(bucket)
                .order_by(bucket)
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            return {"interval": interval, "buckets": [{"key": str(k), "value": float(v or 0.0)} for k, v in rows]}

        if metric_name == "repeat_contact_by_queue":
            stmt = (
                select(
                    Interaction.queue_id.label("queue_id"),
                    func.max(Interaction.queue_name).label("queue_name"),
                    func.count(literal(1)).label("total"),
                    func.sum(case((Interaction.repeat_contact.is_(True), 1), else_=0)).label("repeat_count"),
                )
                .where(*preds, Interaction.queue_id.isnot(None))
                .group_by(Interaction.queue_id)
                .order_by(func.sum(case((Interaction.repeat_contact.is_(True), 1), else_=0)).desc())
                .limit(10)
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            return [
                {
                    "label": str(row.queue_name or row.queue_id or "Unknown"),
                    "count": int(row.repeat_count or 0),
                    "rate": self._round_rate(float(row.repeat_count or 0) / float(row.total or 1) * 100.0),
                }
                for row in rows
                if int(row.repeat_count or 0) > 0
            ]

        if metric_name == "repeat_contact_by_channel":
            stmt = (
                select(
                    Interaction.channel.label("channel"),
                    func.count(literal(1)).label("total"),
                    func.sum(case((Interaction.repeat_contact.is_(True), 1), else_=0)).label("repeat_count"),
                )
                .where(*preds, Interaction.channel.isnot(None))
                .group_by(Interaction.channel)
                .order_by(func.sum(case((Interaction.repeat_contact.is_(True), 1), else_=0)).desc())
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            return [
                {
                    "label": str(row.channel or "Unknown").title(),
                    "count": int(row.repeat_count or 0),
                    "rate": self._round_rate(float(row.repeat_count or 0) / float(row.total or 1) * 100.0),
                }
                for row in rows
                if int(row.repeat_count or 0) > 0
            ]

        if metric_name == "disposition_distribution":
            stmt = (
                select(
                    Interaction.disposition_name.label("disposition_name"),
                    func.max(Disposition.category).label("category"),
                    func.count(literal(1)).label("count"),
                )
                .select_from(Interaction)
                .outerjoin(
                    Disposition,
                    and_(
                        Disposition.tenant_id == Interaction.tenant_id,
                        Disposition.name == Interaction.disposition_name,
                        Disposition.is_active.is_(True),
                    ),
                )
                .where(*preds, Interaction.disposition_name.isnot(None))
                .group_by(Interaction.disposition_name)
                .order_by(func.count(literal(1)).desc())
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            return self._disposition_distribution_rows(rows)

        if metric_name == "top_dispositions":
            stmt = (
                select(
                    Interaction.disposition_name.label("disposition_name"),
                    func.max(Disposition.category).label("category"),
                    func.count(literal(1)).label("count"),
                )
                .select_from(Interaction)
                .outerjoin(
                    Disposition,
                    and_(
                        Disposition.tenant_id == Interaction.tenant_id,
                        Disposition.name == Interaction.disposition_name,
                        Disposition.is_active.is_(True),
                    ),
                )
                .where(*preds, Interaction.disposition_name.isnot(None))
                .group_by(Interaction.disposition_name)
                .order_by(func.count(literal(1)).desc())
                .limit(10)
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            return self._disposition_distribution_rows(rows)

        if metric_name == "disposition_by_agent":
            stmt = (
                select(
                    Interaction.agent_id.label("agent_id"),
                    func.max(Interaction.agent_name).label("agent_name"),
                    Interaction.disposition_name.label("disposition_name"),
                    func.count(literal(1)).label("count"),
                )
                .where(*preds, Interaction.disposition_name.isnot(None), Interaction.agent_id.isnot(None))
                .group_by(Interaction.agent_id, Interaction.disposition_name)
                .order_by(func.count(literal(1)).desc())
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            return [
                {
                    "agent_id": str(r.agent_id),
                    "agent_name": str(r.agent_name or r.agent_id),
                    "disposition_name": str(r.disposition_name),
                    "count": int(r.count),
                }
                for r in rows
            ]

        if metric_name == "disposition_by_queue":
            stmt = (
                select(
                    Interaction.queue_id.label("queue_id"),
                    func.max(Interaction.queue_name).label("queue_name"),
                    Interaction.disposition_name.label("disposition_name"),
                    func.count(literal(1)).label("count"),
                )
                .where(*preds, Interaction.disposition_name.isnot(None), Interaction.queue_id.isnot(None))
                .group_by(Interaction.queue_id, Interaction.disposition_name)
                .order_by(func.count(literal(1)).desc())
            )
            stmt = await self._apply_bu(stmt, user, Interaction)
            rows = (await self.session.execute(stmt)).all()
            return [
                {
                    "queue_id": str(r.queue_id),
                    "queue_name": str(r.queue_name or r.queue_id),
                    "disposition_name": str(r.disposition_name),
                    "count": int(r.count),
                }
                for r in rows
            ]

        # Heatmap metrics
        if metric_name in ("volume_heatmap", "aht_heatmap", "abandon_heatmap"):
            dow_col, hour_col = self._heatmap_cols()

            if metric_name == "volume_heatmap":
                stmt = (
                    select(dow_col.label("dow"), hour_col.label("hour"), func.count(literal(1)).label("value"))
                    .where(*preds)
                    .group_by(dow_col, hour_col)
                )
                if user is not None:
                    stmt = await self._bu.apply_bu_filter(stmt, user, Interaction, self.session)
                rows = (await self.session.execute(stmt)).all()
                matrix = [[0 for _ in range(24)] for _ in range(7)]
                for dow, hour, value in rows:
                    matrix[int(dow)][int(hour)] = int(value)
                return {"day_of_week": list(range(7)), "hour_of_day": list(range(24)), "values": matrix}

            if metric_name == "aht_heatmap":
                handle_seconds = interaction_handle_seconds()
                stmt = (
                    select(dow_col.label("dow"), hour_col.label("hour"), func.avg(handle_seconds.cast(Float)).label("value"))
                    .where(*completed_preds, handle_seconds > 0)
                    .group_by(dow_col, hour_col)
                )
                stmt = await self._apply_bu(stmt, user, Interaction)
                rows = (await self.session.execute(stmt)).all()
                matrix = [[0.0 for _ in range(24)] for _ in range(7)]
                for dow, hour, value in rows:
                    matrix[int(dow)][int(hour)] = float(value or 0.0)
                return {"day_of_week": list(range(7)), "hour_of_day": list(range(24)), "values": matrix}

            # abandon_heatmap
            total_sub = (
                select(dow_col.label("dow"), hour_col.label("hour"), func.count(literal(1)).label("total"))
                .where(*preds)
                .group_by(dow_col, hour_col)
            )
            total_sub = (await self._apply_bu(total_sub, user, Interaction)).subquery()
            abandoned_sub = (
                select(dow_col.label("dow"), hour_col.label("hour"), func.count(literal(1)).label("abandoned"))
                .where(*preds, Interaction.abandoned.is_(True))
                .group_by(dow_col, hour_col)
            )
            abandoned_sub = (await self._apply_bu(abandoned_sub, user, Interaction)).subquery()
            join_stmt = (
                select(
                    total_sub.c.dow,
                    total_sub.c.hour,
                    (cast(abandoned_sub.c.abandoned, Float) / cast(total_sub.c.total, Float) * 100.0).label("value"),
                )
                .select_from(total_sub.outerjoin(abandoned_sub, (abandoned_sub.c.dow == total_sub.c.dow) & (abandoned_sub.c.hour == total_sub.c.hour)))
            )
            rows = (await self.session.execute(join_stmt)).all()
            matrix = [[0.0 for _ in range(24)] for _ in range(7)]
            for dow, hour, value in rows:
                matrix[int(dow)][int(hour)] = self._round_rate(float(value or 0.0))
            return {"day_of_week": list(range(7)), "hour_of_day": list(range(24)), "values": matrix}

        raise ValueError(f"Unsupported metric: {metric_name}")

