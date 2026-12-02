"""Amazon Connect contact chain and outcome columns (metric audit, 2026-12-01).

Stores InitiationMethod, InitialContactId, PreviousContactId, DisconnectReason and the source
LastUpdateTimestamp, plus is_transfer_leg (transfer, queue transfer or callback contact) and
handed_off (contact continued in a next contact). Existing Amazon Connect rows are re-derived
from raw_payload by scripts/reprocess_amazon_connect.py.
"""

from __future__ import annotations

from alembic import op

revision = "0012_contact_chain"
down_revision = "0011_restore_user_tenant_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for ddl in (
        "ADD COLUMN IF NOT EXISTS initiation_method VARCHAR",
        "ADD COLUMN IF NOT EXISTS initial_contact_id VARCHAR",
        "ADD COLUMN IF NOT EXISTS previous_contact_id VARCHAR",
        "ADD COLUMN IF NOT EXISTS is_transfer_leg BOOLEAN NOT NULL DEFAULT false",
        "ADD COLUMN IF NOT EXISTS handed_off BOOLEAN NOT NULL DEFAULT false",
        "ADD COLUMN IF NOT EXISTS disconnect_reason VARCHAR",
        "ADD COLUMN IF NOT EXISTS source_updated_at TIMESTAMPTZ",
    ):
        op.execute(f"ALTER TABLE interactions {ddl}")
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_interactions_initial_contact"
        " ON interactions(tenant_id, initial_contact_id) WHERE initial_contact_id IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_interactions_previous_contact"
        " ON interactions(tenant_id, previous_contact_id) WHERE previous_contact_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_interactions_previous_contact")
    op.execute("DROP INDEX IF EXISTS idx_interactions_initial_contact")
    for col in (
        "source_updated_at",
        "disconnect_reason",
        "handed_off",
        "is_transfer_leg",
        "previous_contact_id",
        "initial_contact_id",
        "initiation_method",
    ):
        op.execute(f"ALTER TABLE interactions DROP COLUMN IF EXISTS {col}")
