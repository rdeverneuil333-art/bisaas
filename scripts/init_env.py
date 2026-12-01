"""Create a local development .env from .env.example with generated secrets.

Generates the RS256 JWT key pair and the Fernet ENCRYPTION_KEY, and blanks
optional integration placeholders (AI keys, OAuth, SMTP) so the app treats
those features as not configured.

Run from the repository root. No local Python needed:
    docker run --rm -v "${PWD}:/w" -w /w python:3.11-slim \
        sh -c "pip install -q cryptography && python scripts/init_env.py"

Refuses to overwrite an existing .env unless --force is passed.
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / ".env.example"
TARGET = ROOT / ".env"

# Optional settings whose example placeholder would make the app think the
# feature is configured. Blank them for a local run.
BLANK_KEYS = {
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "MICROSOFT_CLIENT_ID",
    "MICROSOFT_CLIENT_SECRET",
    "MAIL_SERVER",
}


def _one_line(pem: bytes) -> str:
    return pem.decode().strip().replace("\n", "\\n")


def main() -> int:
    if TARGET.is_dir():
        print(".env is a directory (Docker creates one if compose ran before .env existed).")
        print("Delete that folder and run this script again.")
        return 1
    if TARGET.exists() and "--force" not in sys.argv:
        print(".env already exists. Pass --force to regenerate it (this invalidates existing logins).")
        return 1

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    values = {
        "JWT_PRIVATE_KEY": _one_line(private_pem),
        "JWT_PUBLIC_KEY": _one_line(public_pem),
        "ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),
    }

    out_lines = []
    for line in EXAMPLE.read_text().splitlines():
        name = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if name in values:
            line = f"{name}={values[name]}"
        elif name in BLANK_KEYS:
            line = f"{name}="
        out_lines.append(line)

    TARGET.write_text("\n".join(out_lines) + "\n")
    print(f"Wrote {TARGET.name} with generated JWT keys and ENCRYPTION_KEY.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
