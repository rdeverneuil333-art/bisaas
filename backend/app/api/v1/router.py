from fastapi import APIRouter

from app.api.v1.routers import (
    agents,
    ai_query,
    auth,
    admin,
    campaigns,
    connectors,
    interactions,
    metrics,
    queues,
    reports,
    dashboards,
    help,
    simulation,
    version,
    webhooks,
)
from app.api.v1.ws import ws_router


api_v1_router = APIRouter()

api_v1_router.include_router(auth.router)
api_v1_router.include_router(metrics.router)
api_v1_router.include_router(campaigns.router)
api_v1_router.include_router(agents.router)
api_v1_router.include_router(queues.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(dashboards.router)
api_v1_router.include_router(help.router)
api_v1_router.include_router(interactions.router)
api_v1_router.include_router(admin.router)
api_v1_router.include_router(ai_query.router)
api_v1_router.include_router(connectors.router)
api_v1_router.include_router(simulation.router, prefix="/simulation", tags=["Simulation"])
api_v1_router.include_router(version.router)
api_v1_router.include_router(webhooks.router)
api_v1_router.include_router(ws_router)

