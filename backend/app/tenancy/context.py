from __future__ import annotations

from dataclasses import dataclass
import uuid


@dataclass(frozen=True)
class TenantContext:
    tenant_id: uuid.UUID

