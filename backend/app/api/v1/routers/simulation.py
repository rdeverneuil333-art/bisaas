from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.security import require_roles
from app.db.models import Agent, User as UserModel
from app.db.session import create_engine_from_settings, create_session_factory
from app.services.simulation_engine import SimulationConfig, SimulationEngine
from app.tenancy.context import TenantContext
from app.tenancy.dependencies import tenant_required

router = APIRouter(tags=["Simulation"])


async def require_simulation_enabled() -> None:
    if not get_settings().simulation_allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Simulation is disabled in this environment.",
        )


class SimulationStartRequest(BaseModel):
    speed_multiplier: float = 1.0
    abandon_rate_override: Optional[float] = None
    aht_override_seconds: Optional[int] = None
    active_agents_override: int = Field(default=50, ge=1)
    inject_sla_breach: bool = False
    inject_spike: bool = False
    inject_agent_dropout: int = 0
    outbound_rate: float = 0.15


class SimulationEventRequest(BaseModel):
    event_type: str
    duration_seconds: int = Field(..., ge=1)
    agent_count: Optional[int] = None


async def _count_tenant_agents(tenant_id) -> int:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        stmt = (
            select(func.count())
            .select_from(Agent)
            .where(Agent.tenant_id == tenant_id, Agent.is_active.is_(True))
        )
        return int((await session.execute(stmt)).scalar_one() or 0)


async def _build_config(body: SimulationStartRequest, tenant: TenantContext) -> SimulationConfig:
    total_agents = await _count_tenant_agents(tenant.tenant_id)
    if total_agents == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active agents found for this tenant. Seed demo data first.",
        )
    if body.active_agents_override > total_agents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"active_agents_override cannot exceed {total_agents} active agents.",
        )
    return SimulationConfig(
        tenant_id=tenant.tenant_id,
        speed_multiplier=body.speed_multiplier,
        abandon_rate_override=body.abandon_rate_override,
        aht_override_seconds=body.aht_override_seconds,
        active_agents_override=body.active_agents_override,
        inject_sla_breach=body.inject_sla_breach,
        inject_spike=body.inject_spike,
        inject_agent_dropout=body.inject_agent_dropout,
        outbound_rate=body.outbound_rate,
    )


@router.post("/start", dependencies=[Depends(require_simulation_enabled)])
async def start_simulation(
    body: SimulationStartRequest,
    _admin: UserModel = Depends(require_roles("admin")),
    tenant: TenantContext = Depends(tenant_required),
) -> dict[str, Any]:
    config = await _build_config(body, tenant)
    await SimulationEngine.start(config)
    return {"started": True, "config": _request_to_config_dict(config)}


@router.post("/restart", dependencies=[Depends(require_simulation_enabled)])
async def restart_simulation(
    body: SimulationStartRequest,
    _admin: UserModel = Depends(require_roles("admin")),
    tenant: TenantContext = Depends(tenant_required),
) -> dict[str, Any]:
    config = await _build_config(body, tenant)
    _instance, deleted = await SimulationEngine.restart(config)
    return {
        "restarted": True,
        "deleted_interactions": deleted,
        "config": _request_to_config_dict(config),
    }


@router.post("/stop", dependencies=[Depends(require_simulation_enabled)])
async def stop_simulation(
    _admin: UserModel = Depends(require_roles("admin")),
    tenant: TenantContext = Depends(tenant_required),
) -> dict[str, bool]:
    await SimulationEngine.stop(tenant.tenant_id)
    return {"stopped": True}


@router.post("/pause", dependencies=[Depends(require_simulation_enabled)])
async def pause_simulation(
    _admin: UserModel = Depends(require_roles("admin")),
    tenant: TenantContext = Depends(tenant_required),
) -> dict[str, bool]:
    if not SimulationEngine.pause_for(tenant.tenant_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Simulation is not running.",
        )
    return {"paused": True}


@router.post("/resume", dependencies=[Depends(require_simulation_enabled)])
async def resume_simulation(
    _admin: UserModel = Depends(require_roles("admin")),
    tenant: TenantContext = Depends(tenant_required),
) -> dict[str, bool]:
    if not SimulationEngine.resume_for(tenant.tenant_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Simulation is not running.",
        )
    return {"paused": False}


@router.get("/status", dependencies=[Depends(require_simulation_enabled)])
async def simulation_status(
    _admin: UserModel = Depends(require_roles("admin")),
    tenant: TenantContext = Depends(tenant_required),
) -> dict[str, Any]:
    result = SimulationEngine.status(tenant.tenant_id)
    result["total_agents"] = await _count_tenant_agents(tenant.tenant_id)
    return result


@router.post("/event", dependencies=[Depends(require_simulation_enabled)])
async def inject_simulation_event(
    body: SimulationEventRequest,
    _admin: UserModel = Depends(require_roles("admin")),
    tenant: TenantContext = Depends(tenant_required),
) -> dict[str, Any]:
    engine = SimulationEngine.get(tenant.tenant_id)
    if engine is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Simulation is not running. Start it first.",
        )

    if body.event_type == "agent_dropout" and body.agent_count is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="agent_count is required for agent_dropout events.",
        )

    try:
        await engine.inject_event(
            body.event_type,
            body.duration_seconds,
            agent_count=body.agent_count,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return {
        "event_injected": body.event_type,
        "reverts_in_seconds": body.duration_seconds,
    }


def _request_to_config_dict(config: SimulationConfig) -> dict[str, Any]:
    return {
        "tenant_id": str(config.tenant_id),
        "speed_multiplier": config.speed_multiplier,
        "abandon_rate_override": config.abandon_rate_override,
        "aht_override_seconds": config.aht_override_seconds,
        "active_agents_override": config.active_agents_override,
        "inject_sla_breach": config.inject_sla_breach,
        "inject_spike": config.inject_spike,
        "inject_agent_dropout": config.inject_agent_dropout,
        "outbound_rate": config.outbound_rate,
    }
