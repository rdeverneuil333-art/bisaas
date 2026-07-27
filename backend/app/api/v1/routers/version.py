from __future__ import annotations

from fastapi import APIRouter

from app.core.version import get_app_version

router = APIRouter(prefix="/version", tags=["version"])


@router.get("")
async def get_version() -> dict:
    return {"version": get_app_version(), "name": "CCPulse"}
