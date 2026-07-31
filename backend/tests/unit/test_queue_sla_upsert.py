from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import Base, Queue, Tenant
from connectors.base import BaseConnector


class _StubConnector(BaseConnector):
    platform = "stub"

    def normalise_interaction(self, raw):
        raise NotImplementedError

    def normalise_agent(self, raw):
        raise NotImplementedError

    def verify_webhook_signature(self, payload, signature):
        return True

    async def _iterate_agents_raw(self):
        if False:
            yield {}

    async def _iterate_queues_raw(self):
        if False:
            yield {}


@pytest.mark.anyio
async def test_upsert_queue_preserves_existing_sla_on_sync():
    tenant_id = uuid.uuid4()
    connector_id = uuid.uuid4()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        session.add(
            Tenant(
                tenant_id=tenant_id,
                name="Test",
                slug="test",
                plan_tier="starter",
                is_active=True,
                settings={"realtime_sla_seconds": 25, "realtime_sla_percent": 85.0, "short_abandon_seconds": 12},
            )
        )
        await session.commit()

        connector = _StubConnector(
            connector_id=connector_id,
            tenant_id=tenant_id,
            platform="stub",
            credentials={},
        )

        await connector._upsert_queue(
            session,
            {
                "tenant_id": tenant_id,
                "connector_id": connector_id,
                "external_id": "queue-1",
                "queue_id": "queue-1",
                "name": "Support",
                "channel": "voice",
                "sla_target_seconds": 20,
                "sla_target_percent": 80.0,
            },
        )
        await session.commit()

        row = (
            await session.execute(
                select(Queue).where(
                    Queue.tenant_id == tenant_id,
                    Queue.external_id == "queue-1",
                    Queue.connector_id == connector_id,
                )
            )
        ).scalar_one()
        assert row.sla_target_seconds == 25
        assert row.sla_target_percent == 85.0
        assert row.short_abandon_seconds == 12

        await session.execute(
            update(Queue)
            .where(
                Queue.tenant_id == tenant_id,
                Queue.external_id == "queue-1",
                Queue.connector_id == connector_id,
            )
            .values(sla_target_seconds=90, sla_target_percent=77.0, short_abandon_seconds=5)
        )
        await session.commit()

        session.expire_all()

        await connector._upsert_queue(
            session,
            {
                "tenant_id": tenant_id,
                "connector_id": connector_id,
                "external_id": "queue-1",
                "queue_id": "queue-1",
                "name": "Support Renamed",
                "channel": "voice",
                "sla_target_seconds": 20,
                "sla_target_percent": 80.0,
            },
        )
        await session.commit()

        row = (
            await session.execute(
                select(Queue).where(
                    Queue.tenant_id == tenant_id,
                    Queue.external_id == "queue-1",
                    Queue.connector_id == connector_id,
                )
            )
        ).scalar_one()
        assert row.name == "Support Renamed"
        assert row.sla_target_seconds == 90
        assert row.sla_target_percent == 77.0
        assert row.short_abandon_seconds == 5

    await engine.dispose()


@pytest.mark.anyio
async def test_upsert_queue_uses_tenant_defaults_on_insert():
    tenant_id = uuid.uuid4()
    connector_id = uuid.uuid4()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        session.add(
            Tenant(
                tenant_id=tenant_id,
                name="Test",
                slug="test",
                plan_tier="starter",
                is_active=True,
                settings={"realtime_sla_seconds": 35, "realtime_sla_percent": 88.0, "short_abandon_seconds": 15},
            )
        )
        await session.commit()

        connector = _StubConnector(
            connector_id=connector_id,
            tenant_id=tenant_id,
            platform="stub",
            credentials={},
        )

        await connector._upsert_queue(
            session,
            {
                "tenant_id": tenant_id,
                "connector_id": connector_id,
                "external_id": "queue-new",
                "queue_id": "queue-new",
                "name": "Sales",
                "channel": "voice",
                "sla_target_seconds": 20,
                "sla_target_percent": 80.0,
            },
        )
        await session.commit()

        row = (
            await session.execute(
                select(Queue).where(
                    Queue.tenant_id == tenant_id,
                    Queue.external_id == "queue-new",
                )
            )
        ).scalar_one()
        assert row.sla_target_seconds == 35
        assert row.sla_target_percent == 88.0
        assert row.short_abandon_seconds == 15

    await engine.dispose()
