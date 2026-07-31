from __future__ import annotations

import base64
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.help.guide_content import HELP_CHAPTERS, HELP_META


def _help_images_dir() -> Path:
    candidates = [
        Path(__file__).resolve().parent.parent / "static" / "help" / "images",
        Path(__file__).resolve().parents[3] / "frontend" / "public" / "help" / "images",
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def _image_data_uri(filename: str) -> Optional[str]:
    path = _help_images_dir() / filename
    if not path.exists():
        return None
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _render_list(items: List[str]) -> str:
    if not items:
        return ""
    return "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in items) + "</ul>"


def _render_table(table: Dict[str, Any]) -> str:
    headers = table.get("headers") or []
    rows = table.get("rows") or []
    head = "".join(f"<th>{escape(str(h))}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _render_section(section: Dict[str, Any]) -> str:
    parts = [f'<h3 id="{escape(section["id"])}">{escape(section["title"])}</h3>']
    for paragraph in section.get("paragraphs") or []:
        parts.append(f"<p>{escape(paragraph)}</p>")
    image = section.get("image")
    if image:
        src = _image_data_uri(image.get("src", ""))
        if src:
            parts.append(
                f'<figure><img src="{src}" alt="{escape(image.get("alt", ""))}" style="width:100%;border-radius:12px;border:1px solid #e2e8f0;"/>'
                f'<figcaption>{escape(image.get("caption", ""))}</figcaption></figure>'
            )
    parts.append(_render_list(section.get("bullets") or []))
    if section.get("table"):
        parts.append(_render_table(section["table"]))
    return "\n".join(parts)


def build_help_guide_html() -> str:
    generated = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
    body_parts = [
        f"<h1>{escape(HELP_META['title'])}</h1>",
        (
            f"<p class='meta'>{escape(HELP_META['subtitle'])}<br/>"
            f"Version {escape(HELP_META['version'])} · Updated {escape(HELP_META['updated'])}<br/>"
            f"Generated {generated}</p>"
        ),
    ]
    for chapter in HELP_CHAPTERS:
        body_parts.append(f'<h2 id="{escape(chapter["id"])}">{escape(chapter["title"])}</h2>')
        for section in chapter.get("sections") or []:
            body_parts.append(_render_section(section))

    return f"""
    <html>
      <head>
        <meta charset="utf-8" />
        <style>
          @page {{ margin: 1.8cm; }}
          body {{ font-family: Arial, Helvetica, sans-serif; color: #0f172a; font-size: 11pt; line-height: 1.5; }}
          h1 {{ color: #1A3A6B; font-size: 24pt; margin-bottom: 6px; }}
          h2 {{ color: #1A3A6B; font-size: 16pt; margin-top: 28px; border-bottom: 2px solid #e2e8f0; padding-bottom: 4px; page-break-after: avoid; }}
          h3 {{ color: #334155; font-size: 13pt; margin-top: 18px; page-break-after: avoid; }}
          p.meta {{ color: #64748b; margin-bottom: 24px; }}
          p {{ margin: 8px 0; }}
          ul {{ margin: 8px 0 8px 18px; }}
          li {{ margin-bottom: 4px; }}
          figure {{ margin: 14px 0; page-break-inside: avoid; }}
          figcaption {{ font-size: 9pt; color: #64748b; margin-top: 6px; }}
          table {{ width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 9.5pt; page-break-inside: auto; }}
          tr {{ page-break-inside: avoid; }}
          th, td {{ border: 1px solid #e2e8f0; padding: 8px; text-align: left; vertical-align: top; }}
          th {{ background: #f8fafc; }}
        </style>
      </head>
      <body>
        {''.join(body_parts)}
      </body>
    </html>
    """


def render_help_guide_pdf() -> bytes:
    from weasyprint import HTML

    html = build_help_guide_html()
    return HTML(string=html).write_pdf()
