"""Human and JSON renderers."""

from __future__ import annotations

import json
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def dumps(payload: Any) -> str:
    return json.dumps(payload, indent=2, default=json_default, ensure_ascii=False)


def cell(value: Any, width: int = 24) -> str:
    if value is None:
        text = ""
    else:
        text = str(value)
    text = text.replace("\n", " ")
    if len(text) > width:
        return text[: width - 1] + "…"
    return text


def render_table(columns: list[str], rows: list[tuple[Any, ...]], max_width: int = 24) -> str:
    if not columns:
        return "(no columns)"
    shown_cols = columns
    widths = [min(max_width, max(len(col), 3)) for col in shown_cols]
    str_rows: list[list[str]] = []
    for row in rows:
        rendered = [cell(value, max_width) for value in row]
        str_rows.append(rendered)
        for i, value in enumerate(rendered):
            widths[i] = max(widths[i], len(value))
    header = "  ".join(col.ljust(widths[i]) for i, col in enumerate(shown_cols))
    rule = "  ".join("-" * widths[i] for i in range(len(shown_cols)))
    lines = [header, rule]
    for rendered in str_rows:
        lines.append("  ".join(rendered[i].ljust(widths[i]) for i in range(len(shown_cols))))
    if not rows:
        lines.append("(0 rows)")
    return "\n".join(lines)


def saved_percent(full_tokens: int, answer_tokens: int) -> float:
    if full_tokens <= 0:
        return 0.0
    return (1 - (answer_tokens / full_tokens)) * 100


def format_saved(full_tokens: int, answer_tokens: int) -> str:
    saved = saved_percent(full_tokens, answer_tokens)
    if 0 < answer_tokens < full_tokens and saved >= 99.95:
        text = f"{saved:.3f}".rstrip("0").rstrip(".")
    else:
        text = f"{saved:.1f}".rstrip("0").rstrip(".")
    return text


def token_line(full_tokens: int, answer_tokens: int) -> str:
    return (
        f"Full file: {full_tokens} tokens | "
        f"This answer: {answer_tokens} tokens | "
        f"Saved: {format_saved(full_tokens, answer_tokens)}%"
    )


def clean_counted(text: str) -> str:
    """Keep the caller's definition to one plain line."""
    cleaned = " ".join((text or "").split())
    if cleaned.lower().startswith("counted:"):
        cleaned = cleaned.split(":", 1)[1].strip()
    cleaned = cleaned.rstrip(".").strip()
    if not cleaned:
        raise ValueError(
            "--counted needs a short plain-English description of what the query counted."
        )
    return cleaned


def source_label(display: str) -> str:
    """Short file or sheet name for the counted line."""
    parsed = urlparse(display)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        name = Path(parsed.path).name
        if name and name not in {"edit", "export", "pub"}:
            return name
        return display
    return Path(display).name or display


def counted_line(description: str, rows: int, source: str) -> str:
    return f"Counted: {description}. Checked {rows:,} rows in {source}."
