from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.models import AIQueryLog, Connector, User as UserModel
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
        connectors = [{"platform": p, "name": n or p} for p, n in connector_rows]

        return {
            "generated_at": now.isoformat(),
            "today_kpis": kpis_today,
            "last_7_days_trends": trends,
            "agents_top_by_csat": agents_top,
            "agents_bottom_by_csat": agents_bottom,
            "connectors": connectors,
            "queue_activity_note": "Per-queue metrics available via queue endpoints",
        }

    def _context_used_keys(self, snapshot: Dict[str, Any]) -> List[str]:
        return [
            "today_kpis",
            "last_7_days_trends",
            "agents_top_by_csat",
            "agents_bottom_by_csat",
            "connectors",
        ]

    async def _call_ai(self, question: str, context_snapshot: Dict[str, Any]) -> tuple[str, int, str]:
        provider = (self.settings.AI_PROVIDER or "anthropic").lower()
        user_message = f"Context: {json.dumps(context_snapshot)}\nQuestion: {question}"

        if provider == "anthropic" and self.settings.ANTHROPIC_API_KEY:
            return await self._call_anthropic(user_message)
        if provider == "openai" and self.settings.OPENAI_API_KEY:
            return await self._call_openai(user_message)
        raise RuntimeError("No AI provider configured")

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
            resp = await client.post("https://api.anthropic.com/v1/messages", json=payload, headers=headers)
            resp.raise_for_status()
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
            resp = await client.post("https://api.openai.com/v1/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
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
