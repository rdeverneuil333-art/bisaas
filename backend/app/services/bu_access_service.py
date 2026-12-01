from __future__ import annotations

from dataclasses import dataclass
import uuid
from typing import Any, Dict, Iterable, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BusinessUnit, User as UserModel, Agent, Queue, Interaction


class BUAccessService:
    def get_user_bu_ids(self, user: UserModel) -> List[uuid.UUID]:
        raw = getattr(user, "bu_ids", None)
        if not raw:
            return []
        out: List[uuid.UUID] = []
        for item in raw:
            try:
                out.append(uuid.UUID(str(item)))
            except Exception:
                # Ignore malformed entries silently.
                continue
        return out

    def is_unrestricted(self, user: UserModel) -> bool:
        if user.role == "admin":
            return True
        return len(self.get_user_bu_ids(user)) == 0

    async def expand_with_descendants(
        self, session: AsyncSession, *, tenant_id: uuid.UUID, bu_ids: Iterable[uuid.UUID]
    ) -> Set[uuid.UUID]:
        # Parent access includes all active children.
        stmt = select(BusinessUnit.bu_id, BusinessUnit.parent_bu_id).where(
            BusinessUnit.tenant_id == tenant_id, BusinessUnit.is_active.is_(True)
        )
        rows = (await session.execute(stmt)).all()
        children_by_parent: Dict[Optional[uuid.UUID], List[uuid.UUID]] = {}
        for bu_id, parent_id in rows:
            children_by_parent.setdefault(parent_id, []).append(bu_id)

        allowed: Set[uuid.UUID] = set()
        queue: List[uuid.UUID] = [*bu_ids]
        while queue:
            current = queue.pop()
            if current in allowed:
                continue
            allowed.add(current)
            for child in children_by_parent.get(current, []):
                if child not in allowed:
                    queue.append(child)
        return allowed

    async def apply_bu_filter(self, query, user: UserModel, model, session: AsyncSession):
        """
        Apply BU scoping silently.

        - If unrestricted: return query unchanged
        - If model has .bu_id: filter that column by allowed BUs
        - If model is Interaction: see ``interaction_bu_condition``
        """
        if self.is_unrestricted(user):
            return query

        base_bu_ids = self.get_user_bu_ids(user)
        allowed = await self.expand_with_descendants(session, tenant_id=user.tenant_id, bu_ids=base_bu_ids)
        if not allowed:
            return query

        if model is Interaction:
            return query.where(interaction_bu_condition(allowed))

        if hasattr(model, "bu_id"):
            return query.where(model.bu_id.in_(list(allowed)))

        return query



def interaction_bu_condition(allowed_bu_ids):
    """SQL condition: the interaction belongs to one of ``allowed_bu_ids``.

    An interaction with an agent belongs to the agent's BU (unchanged rule).
    An interaction with no agent (queue abandon, IVR-only call) belongs to the
    BU that owns its queue; before this it was visible to no restricted user. Shared by metrics,
    reports, drill-down and the live snapshot so all paths scope identically.
    """
    from sqlalchemy import and_, exists, or_

    from sqlalchemy.orm import aliased

    from app.db.models import Queue

    # Aliases so the subqueries never auto-correlate with an outer Agent/Queue join.
    ag = aliased(Agent)
    qu = aliased(Queue)

    allowed = list(allowed_bu_ids)
    agent_in_bu = exists(
        select(1).select_from(ag).where(
            ag.tenant_id == Interaction.tenant_id,
            ag.connector_id == Interaction.connector_id,
            ag.external_id == Interaction.agent_id,
            ag.bu_id.in_(allowed),
        )
    )
    queue_in_bu = exists(
        select(1).select_from(qu).where(
            qu.tenant_id == Interaction.tenant_id,
            qu.connector_id == Interaction.connector_id,
            qu.external_id == Interaction.queue_id,
            qu.bu_id.in_(allowed),
        )
    )
    return or_(agent_in_bu, and_(Interaction.agent_id.is_(None), queue_in_bu))
