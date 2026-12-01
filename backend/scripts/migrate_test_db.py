"""Apply Alembic migrations to the test Postgres at TEST_POSTGRES_URL (used by CI).

Generates throwaway keys for the settings Alembic's env.py loads; nothing here is a real secret.
"""
from __future__ import annotations

import os
import subprocess
import sys

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def main() -> int:
    url = os.environ.get("TEST_POSTGRES_URL")
    if not url:
        print("TEST_POSTGRES_URL not set", file=sys.stderr)
        return 1
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    env = dict(
        os.environ,
        DATABASE_URL=url,
        REDIS_URL=os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        ENCRYPTION_KEY=Fernet.generate_key().decode(),
        JWT_PRIVATE_KEY=key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode(),
        JWT_PUBLIC_KEY=key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode(),
    )
    return subprocess.call([sys.executable, "-m", "alembic", "upgrade", "head"], env=env)


if __name__ == "__main__":
    raise SystemExit(main())
