from __future__ import annotations

import json
import time
import uuid
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.models import AIQueryLog, Connector, Interaction, Queue, User as UserModel
from app.services.metrics_engine import MetricFilters, MetricsEngine

SYSTEM_PROMPT = """You are an expert contact centre analyst AI assistant.
You have access to real-time and historical performance data for this
contact centre operation. Answer the user question using only the
data provided in the context. Be specific: quote actual numbers.
If a trend is notable, explain it. If the data does not contain
enough information to answer, say so clearly.
Keep answers concise — 3 to 6 sentences maximum.
Do not suggest contacting support. Do not make up data.
Format numbers consistently: percentages to 1 decimal place,
durations as Xm Ys, scores to 2 decimal places."""


class AiQueryService:
    def __init__(self, session: AsyncSession, settings: Optional[Settings] = None) -> None:
        self.session = session
        self.settings = settings or get_settings()

    async def _build_context_snapshot(self, tenant_id: uuid.UUID, user: UserModel) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        today_start = datetime.combine(now.date(), datetime.min.time()).replace(tzinfo=timezone.utc)
        week_start = today_start - timedelta(days=7)

        engine = MetricsEngine(self.session)
        today_filters = MetricFilters(date_from=today_start, date_to=now)
        week_filters = MetricFilters(date_from=week_start, date_to=now, group_by="day")

        kpis_today = {
            "total_interactions": await engine.compute("total_interactions", tenant_id, today_filters, user=user),
            "abandon_rate": await engine.compute("abandon_rate", tenant_id, today_filters, user=user),
            "avg_handle_time": await engine.compute("avg_handle_time", tenant_id, today_filters, user=user),
            "service_level": await engine.compute("service_level", tenant_id, today_filters, user=user),
            "csat_avg": await engine.compute("csat_avg", tenant_id, today_filters, user=user),
            "fcr_rate": await engine.compute("fcr_rate", tenant_id, today_filters, user=user),
        }

        trends = {}
        for metric_key, trend_name in [
            ("volume_trend", "volume"),
            ("aht_trend", "aht"),
            ("abandon_rate_trend", "abandon_rate"),
            ("sla_trend", "sla"),
            ("csat_trend", "csat"),
        ]:
            result = await engine.compute(metric_key, tenant_id, week_filters, user=user)
            trends[trend_name] = result

        ranking = await engine.compute("agent_ranking", tenant_id, week_filters, user=user)
        agents_top = ranking.get("agents", [])[:10] if isinstance(ranking, dict) else []
        agents_bottom = list(reversed(agents_top[-10:])) if agents_top else []

        connector_rows = (
            await self.session.execute(
                select(Connector.platform, Connector.display_name).where(
                    Connector.tenant_id == tenant_id, Connector.is_active.is_(True)
                )
            )
        ).all()
        queue_rows = (
            await self.session.execute(
                select(Queue.external_id, Queue.name).where(Queue.tenant_id == tenant_id)
            )
        ).all()

        connectors = [{"platform": p, "name": n or p} for p, n in connector_rows]

        queue_catalog: Dict[str, str] = {
            str(queue_id): (queue_name or str(queue_id))
            for queue_id, queue_name in queue_rows
            if queue_id
        }
        interaction_queue_rows = (
            await self.session.execute(
                select(
                    Interaction.queue_id,
                    func.max(Interaction.queue_name).label("queue_name"),
                )
                .where(
                    Interaction.tenant_id == tenant_id,
                    Interaction.started_at >= today_start,
                    Interaction.started_at <= now,
                    Interaction.queue_id.isnot(None),
                )
                .group_by(Interaction.queue_id)
            )
        ).all()
        for queue_id, queue_name in interaction_queue_rows:
            if queue_id:
                queue_catalog.setdefault(str(queue_id), queue_name or str(queue_id))

        queue_performance: List[Dict[str, Any]] = []
        for queue_id, queue_name in queue_catalog.items():
            queue_filters = MetricFilters(
                date_from=today_start,
                date_to=now,
                queue_ids=[str(queue_id)],
            )
            calls_offered = await engine.compute(
                "calls_offered", tenant_id, queue_filters, user=user
            )
            service_level = await engine.compute(
                "service_level", tenant_id, queue_filters, user=user
            )
            abandon_rate = await engine.compute(
                "abandon_rate", tenant_id, queue_filters, user=user
            )
            queue_performance.append(
                {
                    "queue_name": queue_name or str(queue_id),
                    "calls_offered": float(calls_offered or 0),
                    "service_level": float(service_level or 0),
                    "abandon_rate": float(abandon_rate or 0),
                }
            )

        queue_performance.sort(key=lambda row: row["calls_offered"], reverse=True)
        queue_performance = queue_performance[:10]

        return {
            "generated_at": now.isoformat(),
            "today_kpis": kpis_today,
            "last_7_days_trends": trends,
            "agents_top_by_csat": agents_top,
            "agents_bottom_by_csat": agents_bottom,
            "connectors": connectors,
            "queue_performance": queue_performance,
        }

    def _context_used_keys(self, snapshot: Dict[str, Any]) -> List[str]:
        return [
            "today_kpis",
            "last_7_days_trends",
            "agents_top_by_csat",
            "agents_bottom_by_csat",
            "connectors",
            "queue_performance",
        ]

    def _provider_key(self, provider: str) -> Optional[str]:
        if provider == "anthropic":
            return self.settings.ANTHROPIC_API_KEY
        if provider == "openai":
            return self.settings.OPENAI_API_KEY
        return None

    def _raise_provider_http_error(self, provider: str, exc: httpx.HTTPStatusError) -> None:
        status = exc.response.status_code
        if status == 401:
            raise RuntimeError(
                f"{provider.title()} API key is invalid or unauthorized. "
                f"Check {provider.upper()}_API_KEY in .env and restart the backend."
            ) from exc
        if status == 403:
            raise RuntimeError(
                f"{provider.title()} API access denied. Verify billing, model access, and key permissions."
            ) from exc
        if status == 429:
            detail = ""
            try:
                body = exc.response.json()
                detail = str(body.get("error", {}).get("message") or body.get("detail") or "")
            except Exception:
                detail = exc.response.text[:200]
            hint = detail or "Rate limit or quota exceeded."
            raise RuntimeError(
                f"{provider.title()} API rate limit reached. {hint} "
                "Check your OpenAI billing/quota at platform.openai.com, or wait a minute and retry."
            ) from exc
        raise RuntimeError(f"{provider.title()} API request failed with HTTP {status}.") from exc

    def _compact_trend(self, series: Any, *, limit: int = 14) -> Any:
        if isinstance(series, list):
            return series[-limit:]
        if isinstance(series, dict):
            compact: Dict[str, Any] = {}
            for key, value in series.items():
                if isinstance(value, list):
                    compact[key] = value[-limit:]
                else:
                    compact[key] = value
            return compact
        return series

    def _compact_context_snapshot(self, snapshot: Dict[str, Any]) -> Dict[str, Any]:
        trends = snapshot.get("last_7_days_trends") or {}
        compact_trends = {
            name: self._compact_trend(value)
            for name, value in trends.items()
        }
        return {
            **snapshot,
            "last_7_days_trends": compact_trends,
            "agents_top_by_csat": (snapshot.get("agents_top_by_csat") or [])[:10],
            "agents_bottom_by_csat": (snapshot.get("agents_bottom_by_csat") or [])[:10],
        }

    async def _post_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        provider: str,
        json: Dict[str, Any],
        headers: Dict[str, str],
        max_attempts: int = 3,
    ) -> httpx.Response:
        last_exc: httpx.HTTPStatusError | None = None
        for attempt in range(max_attempts):
            resp = await client.post(url, json=json, headers=headers)
            if resp.status_code != 429:
                try:
                    resp.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    self._raise_provider_http_error(provider, exc)
                return resp

            last_exc = httpx.HTTPStatusError(
                "Rate limited",
                request=resp.request,
                response=resp,
            )
            if attempt + 1 >= max_attempts:
                self._raise_provider_http_error(provider, last_exc)

            retry_after = resp.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt
            await asyncio.sleep(min(delay, 10))

        if last_exc is not None:
            self._raise_provider_http_error(provider, last_exc)
        raise RuntimeError(f"{provider.title()} API request failed.")

    async def _call_ai(self, question: str, context_snapshot: Dict[str, Any]) -> tuple[str, int, str]:
        provider = (self.settings.AI_PROVIDER or "anthropic").lower()
        compact_context = self._compact_context_snapshot(context_snapshot)
        user_message = f"Context: {json.dumps(compact_context)}\nQuestion: {question}"
        api_key = self._provider_key(provider)

        if not api_key or api_key.strip() in {"", "REPLACE_ME"}:
            raise RuntimeError(
                f"No AI provider configured. Set AI_PROVIDER and a valid {provider.upper()}_API_KEY in .env."
            )

        if provider == "anthropic":
            return await self._call_anthropic(user_message)
        if provider == "openai":
            return await self._call_openai(user_message)
        raise RuntimeError(f"Unsupported AI_PROVIDER '{provider}'. Use 'anthropic' or 'openai'.")

    async def _call_anthropic(self, user_message: str) -> tuple[str, int, str]:
        payload = {
            "model": "claude-sonnet-4-6",
            "max_tokens": 600,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": user_message}],
        }
        headers = {
            "x-api-key": self.settings.ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await self._post_with_retry(
                client,
                "https://api.anthropic.com/v1/messages",
                provider="anthropic",
                json=payload,
                headers=headers,
            )
            data = resp.json()
        text_blocks = data.get("content") or []
        answer = ""
        if text_blocks and isinstance(text_blocks, list):
            answer = text_blocks[0].get("text", "") if isinstance(text_blocks[0], dict) else str(text_blocks[0])
        tokens = int(data.get("usage", {}).get("output_tokens", 0) or 0)
        return answer, tokens, "anthropic"

    async def _call_openai(self, user_message: str) -> tuple[str, int, str]:
        payload = {
            "model": "gpt-4o",
            "max_tokens": 600,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await self._post_with_retry(
                client,
                "https://api.openai.com/v1/chat/completions",
                provider="openai",
                json=payload,
                headers=headers,
            )
            data = resp.json()
        answer = data["choices"][0]["message"]["content"]
        tokens = int(data.get("usage", {}).get("total_tokens", 0) or 0)
        return answer, tokens, "openai"

    async def answer(self, question: str, tenant_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        user_row = await self.session.execute(select(UserModel).where(UserModel.user_id == user_id))
        user = user_row.scalar_one()

        start = time.perf_counter()
        context_snapshot = await self._build_context_snapshot(tenant_id, user)
        answer, tokens_used, provider = await self._call_ai(question, context_snapshot)
        latency_ms = int((time.perf_counter() - start) * 1000)

        log = AIQueryLog(
            query_id=uuid.uuid4(),
            tenant_id=tenant_id,
            user_id=user_id,
            question=question,
            context_snapshot=context_snapshot,
            ai_response=answer,
            tokens_used=tokens_used,
            latency_ms=latency_ms,
        )
        self.session.add(log)
        await self.session.commit()

        return {
            "answer": answer,
            "context_used": self._context_used_keys(context_snapshot),
            "tokens_used": tokens_used,
            "latency_ms": latency_ms,
            "provider": provider,
            "query_id": str(log.query_id),
        }

    async def rate_query(self, query_id: uuid.UUID, tenant_id: uuid.UUID, user_id: uuid.UUID, rating: int) -> None:
        if rating < 1 or rating > 5:
            raise ValueError("Rating must be between 1 and 5")
        await self.session.execute(
            update(AIQueryLog)
            .where(
                AIQueryLog.query_id == query_id,
                AIQueryLog.tenant_id == tenant_id,
                AIQueryLog.user_id == user_id,
            )
            .values(rating=rating)
        )
        await self.session.commit()
