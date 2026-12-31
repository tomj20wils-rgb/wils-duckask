"""Command-line interface for duckask."""

from __future__ import annotations

import argparse
import sys
from typing import Any

from duckask import __version__
from duckask.ambiguity import HINT, find_vague_words, warning_for
from duckask.format import (
    clean_counted,
    counted_line,
    dumps,
    render_table,
    saved_percent,
    source_label,
    token_line,
)
from duckask.loader import LoadError, load_source
from duckask.safety import UnsafeQueryError, ensure_readonly
from duckask.tokens import ENCODING_NAME, count_tokens

DEFAULT_LIMIT = 20
SAMPLE_ROWS = 5


def _columns(con) -> list[tuple[str, str]]:
    rows = con.execute("DESCRIBE data").fetchall()
    return [(str(name), str(dtype)) for name, dtype, *_ in rows]


def _row_count(con) -> int:
    return int(con.execute("SELECT COUNT(*) FROM data").fetchone()[0])


def _sample(con, n: int = SAMPLE_ROWS) -> tuple[list[str], list[tuple[Any, ...]]]:
    result = con.execute(f"SELECT * FROM data LIMIT {int(n)}")
    columns = [d[0] for d in result.description]
    return columns, result.fetchall()


def _print(text: str) -> None:
    sys.stdout.write(text)
    if not text.endswith("\n"):
        sys.stdout.write("\n")


def cmd_info(source: str, as_json: bool) -> int:
    con, display, text = load_source(source)
    try:
        columns = _columns(con)
        rows = _row_count(con)
        sample_cols, sample_rows = _sample(con)
        full_tokens = count_tokens(text)
        payload = {
            "file": display,
            "rows": rows,
            "column_count": len(columns),
            "columns": [{"name": name, "type": dtype} for name, dtype in columns],
            "sample": [dict(zip(sample_cols, row)) for row in sample_rows],
            "full_file_tokens": full_tokens,
            "encoding": ENCODING_NAME,
        }
        if as_json:
            _print(dumps(payload))
            return 0

        lines = [
            f"File: {display}",
            f"Rows: {rows}",
            f"Columns: {len(columns)}",
            f"Full file: {full_tokens} tokens ({ENCODING_NAME})",
            "",
            "Columns: " + ", ".join(f"{name} {dtype}" for name, dtype in columns),
            "",
            f"Sample ({min(SAMPLE_ROWS, rows)} rows):",
            render_table(sample_cols, sample_rows),
        ]
        _print("\n".join(lines))
        return 0
    finally:
        con.close()


def cmd_sql(source: str, sql: str, limit: int, as_json: bool, counted: str) -> int:
    warning = warning_for(sql)
    try:
        safe_sql = ensure_readonly(sql)
        counted_text = clean_counted(counted)
    except (UnsafeQueryError, ValueError) as exc:
        if as_json:
            _print(dumps({"error": str(exc)}))
        else:
            print(str(exc), file=sys.stderr)
        return 2

    con, display, text = load_source(source)
    try:
        full_tokens = count_tokens(text)
        rows_scanned = _row_count(con)
        source_name = source_label(display)
        note = counted_line(counted_text, rows_scanned, source_name)
        result = con.execute(safe_sql)
        columns = [d[0] for d in result.description] if result.description else []
        fetched = result.fetchmany(limit + 1)
        truncated = len(fetched) > limit
        rows = fetched[:limit]
        table = render_table(columns, rows)
        row_dicts = [dict(zip(columns, row)) for row in rows]
        answer_body = (
            dumps(
                {
                    "columns": columns,
                    "rows": row_dicts,
                    "counted_line": note,
                }
            )
            if as_json
            else f"{table}\n{note}"
        )
        answer_tokens = count_tokens(answer_body)
        summary = token_line(full_tokens, answer_tokens)
        payload = {
            "file": display,
            "sql": safe_sql,
            "limit": limit,
            "truncated": truncated,
            "row_count": len(rows),
            "columns": columns,
            "rows": row_dicts,
            "full_file_tokens": full_tokens,
            "answer_tokens": answer_tokens,
            "saved_percent": round(saved_percent(full_tokens, answer_tokens), 3),
            "token_line": summary,
            "encoding": ENCODING_NAME,
            "warning": warning,
            "counted": counted_text,
            "rows_scanned": rows_scanned,
            "source_name": source_name,
            "counted_line": note,
        }
        if as_json:
            _print(dumps(payload))
            return 0

        if warning:
            print(f"Warning: {warning}", file=sys.stderr)
        _print(table)
        if truncated:
            print(f"(showing {limit} rows; raise --limit to see more)")
        print(note)
        print(summary)
        return 0
    except Exception as exc:
        if as_json:
            _print(dumps({"error": str(exc)}))
        else:
            print(f"Query failed: {exc}", file=sys.stderr)
        return 1
    finally:
        con.close()


def cmd_check(question: str, as_json: bool) -> int:
    words = find_vague_words(question)
    warning = warning_for(question)
    payload = {
        "question": question,
        "vague_words": words,
        "ok": not words,
        "warning": warning,
        "hint": HINT if words else None,
    }
    if as_json:
        _print(dumps(payload))
        return 0 if not words else 0
    if warning:
        _print(warning)
        _print("Rewrite the question with a named metric, then run duckask sql.")
    else:
        _print("No vague ranking words found. Still name the metric in the SQL.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="duckask",
        description=(
            "Ask questions of big spreadsheets without stuffing the whole file into an AI. "
            "Any job is easy with the right tools."
        ),
    )
    parser.add_argument("--version", action="version", version=f"duckask {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    info = sub.add_parser("info", help="Show columns, types, row count, sample, and token cost")
    info.add_argument("file", help="CSV, XLSX, or Google Sheets URL")
    info.add_argument("--json", action="store_true", help="Print JSON for bots")

    sql = sub.add_parser("sql", help="Run a read-only SQL query (table is named data)")
    sql.add_argument("file", help="CSV, XLSX, or Google Sheets URL")
    sql.add_argument("query", help="SELECT or WITH query")
    sql.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Max rows to print (default 20)")
    sql.add_argument(
        "--counted",
        required=True,
        help="Plain-English note of what the query counted, printed under the answer",
    )
    sql.add_argument("--json", action="store_true", help="Print JSON for bots")

    check = sub.add_parser("check", help="Flag vague words such as biggest, best, top, most")
    check.add_argument("question", help="Question to inspect")
    check.add_argument("--json", action="store_true", help="Print JSON for bots")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "info":
            return cmd_info(args.file, args.json)
        if args.command == "sql":
            if args.limit < 1:
                print("--limit must be at least 1", file=sys.stderr)
                return 2
            return cmd_sql(args.file, args.query, args.limit, args.json, args.counted)
        if args.command == "check":
            return cmd_check(args.question, args.json)
        parser.error("Unknown command")
        return 2
    except LoadError as exc:
        if getattr(args, "json", False):
            _print(dumps({"error": str(exc)}))
        else:
            print(str(exc), file=sys.stderr)
        return 1
