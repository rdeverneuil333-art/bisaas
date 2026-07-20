from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.core.security import require_roles
from app.db.models import User as UserModel
from app.services.help_service import render_help_guide_pdf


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
