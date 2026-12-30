"""Keep queries read-only: SELECT or WITH, one statement, no writes."""

from __future__ import annotations

import re

_WRITE_KEYWORDS = (
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "CREATE",
    "ALTER",
    "TRUNCATE",
    "MERGE",
    "REPLACE",
    "ATTACH",
    "DETACH",
    "COPY",
    "EXPORT",
    "IMPORT",
    "INSTALL",
    "LOAD",
    "PRAGMA",
    "CALL",
    "EXECUTE",
    "PREPARE",
    "DEALLOCATE",
    "VACUUM",
    "CHECKPOINT",
    "GRANT",
    "REVOKE",
    "BEGIN",
    "COMMIT",
    "ROLLBACK",
    "SET",
    "RESET",
    "USE",
)

_WRITE_RE = re.compile(
    r"\b(" + "|".join(_WRITE_KEYWORDS) + r")\b",
    re.IGNORECASE,
)
_INTO_RE = re.compile(r"\bINTO\b", re.IGNORECASE)
_FIRST_WORD_RE = re.compile(r"[A-Za-z]+")


class UnsafeQueryError(ValueError):
    """Raised when a query is not a single read-only SELECT/WITH statement."""


def _strip_comments(sql: str) -> str:
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        if ch == "-" and nxt == "-":
            i += 2
            while i < n and sql[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                i += 1
            i = min(n, i + 2)
            out.append(" ")
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                out.append(sql[i])
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        out.append(sql[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _split_statements(sql: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch in ("'", '"'):
            quote = ch
            current.append(ch)
            i += 1
            while i < n:
                current.append(sql[i])
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        current.append(sql[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if ch == ";":
            piece = "".join(current).strip()
            if piece:
                statements.append(piece)
            current = []
            i += 1
            continue
        current.append(ch)
        i += 1
    piece = "".join(current).strip()
    if piece:
        statements.append(piece)
    return statements


def _mask_strings(sql: str) -> str:
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch in ("'", '"'):
            quote = ch
            out.append(" ")
            i += 1
            while i < n:
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def ensure_readonly(sql: str) -> str:
    cleaned = _strip_comments(sql).strip()
    if not cleaned:
        raise UnsafeQueryError("Empty query. Pass a SELECT or WITH statement.")

    statements = _split_statements(cleaned)
    if len(statements) != 1:
        raise UnsafeQueryError("Only one statement is allowed, and it must be read-only.")

    statement = statements[0]
    masked = _mask_strings(statement)
    first = _FIRST_WORD_RE.search(masked)
    if not first or first.group(0).upper() not in {"SELECT", "WITH"}:
        raise UnsafeQueryError(
            "Read-only only: queries must start with SELECT or WITH."
        )

    write = _WRITE_RE.search(masked)
    if write:
        raise UnsafeQueryError(
            f"Read-only only: refused {write.group(1).upper()}."
        )
    if _INTO_RE.search(masked):
        raise UnsafeQueryError("Read-only only: refused SELECT INTO.")
    return statement
