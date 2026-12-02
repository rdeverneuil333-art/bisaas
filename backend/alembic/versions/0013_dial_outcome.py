"""Outbound dial outcome (metric audit, Rob's decision 2026-12-02).

Adds interactions.dial_outcome: answered, voicemail, no_answer, busy, invalid_number,
network_failure, other or not_dialled (app/metrics/dial_outcome.py). Existing Amazon Connect
rows are re-derived from raw_payload by scripts/reprocess_amazon_connect.py.
"""

from __future__ import annotations

from alembic import op

revision = "0013_dial_outcome"
down_revision = "0012_contact_chain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE interactions ADD COLUMN IF NOT EXISTS dial_outcome VARCHAR")


def downgrade() -> None:
    op.execute("ALTER TABLE interactions DROP COLUMN IF EXISTS dial_outcome")
