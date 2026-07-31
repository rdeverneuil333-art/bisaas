from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def _resolve_app_root() -> Path | None:
    candidates = [
        Path("/app"),
        Path(__file__).resolve().parents[3],
    ]
    for root in candidates:
        if (root / "backend" / "alembic.ini").exists():
            return root
    return None


def run_migrations() -> None:
    """Apply pending Alembic migrations (no-op when already at head)."""
    app_root = _resolve_app_root()
    if app_root is None:
        logger.warning("Alembic config not found; skipping database migrations")
        return

    alembic_ini = app_root / "backend" / "alembic.ini"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(alembic_ini), "upgrade", "head"],
        cwd=str(app_root),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        logger.error(
            "Database migration failed:\n%s\n%s",
            result.stdout.strip(),
            result.stderr.strip(),
        )
        raise RuntimeError("Database migration failed")
    if result.stdout.strip():
        logger.info("Database migrations: %s", result.stdout.strip())
    else:
        logger.info("Database migrations up to date")
