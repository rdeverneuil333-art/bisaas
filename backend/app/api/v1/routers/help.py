from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.core.security import require_roles
from app.db.models import User as UserModel
from app.metrics.dictionary_content import get_dictionary_payload
from app.services.help_service import render_help_guide_pdf
from app.services.metrics_dictionary_service import render_metrics_dictionary_pdf


router = APIRouter(prefix="/help", tags=["help"])


@router.get("/guide.pdf")
async def download_help_guide_pdf(
    _: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer", "agent")),
) -> Response:
    pdf_bytes = render_help_guide_pdf()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="CCPulse_User_Guide.pdf"'},
    )


@router.get("/metrics-dictionary")
async def get_metrics_dictionary(
    _: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer", "agent")),
) -> dict:
    return get_dictionary_payload()


@router.get("/metrics-dictionary.pdf")
async def download_metrics_dictionary_pdf(
    _: UserModel = Depends(require_roles("admin", "supervisor", "analyst", "viewer", "agent")),
) -> Response:
    pdf_bytes = render_metrics_dictionary_pdf()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="CCPulse_Metrics_Data_Dictionary.pdf"'},
    )
