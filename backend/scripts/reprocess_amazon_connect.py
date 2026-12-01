"""Re-derive stored Amazon Connect interactions with the current normaliser.

Usage (inside the backend container, with DATABASE_URL etc. set):
    python scripts/reprocess_amazon_connect.py [--tenant <tenant uuid>]
"""
from __future__ import annotations

import argparse
import asyncio
import uuid

from app.core.config import get_settings
from app.db.models import MetricsCache
from app.db.session import create_engine_from_settings, create_session_factory
from app.services.reprocess_contacts import reprocess_amazon_connect


async def main(tenant: str | None) -> None:
    engine = create_engine_from_settings(get_settings())
    async with create_session_factory(engine)() as session:
        result = await reprocess_amazon_connect(session, uuid.UUID(tenant) if tenant else None)
        await session.execute(MetricsCache.__table__.delete())
        await session.commit()
    print(f"updated={result.updated} skipped={result.skipped} failed={result.failed}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", default=None)
    asyncio.run(main(parser.parse_args().tenant))
