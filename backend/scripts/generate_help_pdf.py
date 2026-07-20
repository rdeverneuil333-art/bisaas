"""Generate the CCPulse User Guide PDF to docs/CCPulse_User_Guide.pdf."""

from __future__ import annotations

from pathlib import Path

from app.services.help_service import render_help_guide_pdf


def main() -> None:
    candidates = [
        Path(__file__).resolve().parents[2] / "docs" / "CCPulse_User_Guide.pdf",
        Path("/tmp/CCPulse_User_Guide.pdf"),
    ]
    out_path = candidates[0]
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        out_path = candidates[1]
    out_path.write_bytes(render_help_guide_pdf())
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
