from __future__ import annotations

import asyncio
import uuid

import pytest

from app.services.simulation_engine import SimulationConfig, SimulationEngine


@pytest.mark.anyio
async def test_simulation_pause_and_resume_blocks_generation_loop():
    tenant_id = uuid.uuid4()
    config = SimulationConfig(tenant_id=tenant_id, speed_multiplier=100.0)
    engine = SimulationEngine(config=config)
    engine.started_at = None

    entered_loop = asyncio.Event()
    release_loop = asyncio.Event()

    async def fake_run() -> None:
        await entered_loop.wait()
        while True:
            await engine._wait_if_paused()
            if release_loop.is_set():
                break
            await asyncio.sleep(0)

    task = asyncio.create_task(fake_run())
    entered_loop.set()
    await asyncio.sleep(0.01)

    engine.pause()
    assert engine._paused is True

    resumed = asyncio.Event()

    async def resume_after_delay() -> None:
        await asyncio.sleep(0.05)
        engine.resume()
        resumed.set()

    asyncio.create_task(resume_after_delay())
    await asyncio.wait_for(engine._wait_if_paused(), timeout=1.0)
    assert resumed.is_set()

    release_loop.set()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
