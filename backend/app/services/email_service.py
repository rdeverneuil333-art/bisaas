from __future__ import annotations

import io
import logging
from urllib.parse import quote

from typing import Optional

from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType

from app.core.config import Settings, get_settings

logger = logging.getLogger("ccaas.analytics.email")


class EmailService:
    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._mail: Optional[FastMail] = None
        if self.settings.smtp_configured:
            conf = ConnectionConfig(
                MAIL_USERNAME=self.settings.MAIL_USERNAME or "",
                MAIL_PASSWORD=self.settings.MAIL_PASSWORD or "",
                MAIL_FROM=self.settings.MAIL_FROM or "",
                MAIL_PORT=self.settings.MAIL_PORT,
                MAIL_SERVER=self.settings.MAIL_SERVER or "",
                MAIL_STARTTLS=self.settings.MAIL_STARTTLS,
                MAIL_SSL_TLS=self.settings.MAIL_SSL_TLS,
                USE_CREDENTIALS=bool(self.settings.MAIL_USERNAME),
                VALIDATE_CERTS=True,
            )
            self._mail = FastMail(conf)

    def _configured(self) -> bool:
        return self._mail is not None

    async def send_password_reset(self, email: str, otp: str) -> None:
        if not self._configured():
            logger.warning("SMTP not configured; skipping password reset email to %s", email)
            return
        reset_link = (
            f"{self.settings.FRONTEND_URL.rstrip('/')}/reset-password"
            f"?email={quote(email)}&otp={quote(otp)}"
        )
        body = (
            f"Your password reset code is: {otp}\n\n"
            f"Reset your password using this link:\n{reset_link}\n\n"
            "This code expires in 15 minutes.\n\n"
            "If you did not request a reset, you can ignore this email."
        )
        message = MessageSchema(
            subject="Password reset code",
            recipients=[email],
            body=body,
            subtype=MessageType.plain,
        )
        await self._mail.send_message(message)

    async def send_invite(self, email: str, temp_password: str, tenant_name: str) -> None:
        if not self._configured():
            logger.warning("SMTP not configured; skipping invite email to %s", email)
            return
        body = (
            f"You have been invited to {tenant_name} on CCaaS Analytics.\n\n"
            f"Sign in with your email and this temporary password: {temp_password}\n\n"
            "Please change your password after your first login."
        )
        message = MessageSchema(
            subject=f"Invitation to {tenant_name}",
            recipients=[email],
            body=body,
            subtype=MessageType.plain,
        )
        await self._mail.send_message(message)

    async def send_report_export(
        self,
        recipients: list[str],
        report_name: str,
        format: str,
        file_bytes: bytes,
    ) -> None:
        if not self._configured():
            logger.warning(
                "SMTP not configured; skipping scheduled report email for %s",
                report_name,
            )
            return

        content_types = {
            "csv": "text/csv",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "pdf": "application/pdf",
        }
        content_type = content_types.get(format, "application/octet-stream")
        filename = f"{report_name}.{format}"

        message = MessageSchema(
            subject=f"Scheduled Report: {report_name}",
            recipients=recipients,
            body="Please find your scheduled report attached.",
            subtype=MessageType.plain,
            attachments=[
                {
                    "file": io.BytesIO(file_bytes),
                    "headers": {"Content-Disposition": f'attachment; filename="{filename}"'},
                    "mime_type": content_type,
                }
            ],
        )
        await self._mail.send_message(message)
