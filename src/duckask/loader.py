"""Load CSV, XLSX, and Google Sheets CSV export URLs into a DuckDB table named data."""

from __future__ import annotations

import csv
import io
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import duckdb

USER_AGENT = "wils-duckask/0.1 (+https://wilshq.com)"
GOOGLE_SHEETS_HOSTS = {"docs.google.com", "spreadsheets.google.com"}


class LoadError(RuntimeError):
    """Raised when a spreadsheet cannot be loaded."""


def is_url(source: str) -> bool:
    parsed = urllib.parse.urlparse(source)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def google_sheets_csv_url(source: str) -> str | None:
    parsed = urllib.parse.urlparse(source)
    if parsed.netloc.lower() not in GOOGLE_SHEETS_HOSTS:
        return None
    parts = [p for p in parsed.path.split("/") if p]
    sheet_id = None
    if "d" in parts:
        idx = parts.index("d")
        if idx + 1 < len(parts):
            sheet_id = parts[idx + 1]
    if not sheet_id:
        return None
    query = urllib.parse.parse_qs(parsed.query)
    gid = query.get("gid", ["0"])[0]
    fragment = urllib.parse.parse_qs(parsed.fragment)
    if "gid" in fragment:
        gid = fragment["gid"][0]
    return (
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/export"
        f"?format=csv&gid={gid}"
    )


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.URLError as exc:
        raise LoadError(f"Could not download {url}: {exc}") from exc


def _decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _suffix(source: str) -> str:
    path = urllib.parse.urlparse(source).path if is_url(source) else source
    return Path(path).suffix.lower()


def _connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(database=":memory:")


def _load_csv_path(con: duckdb.DuckDBPyConnection, path: str) -> None:
    con.execute(
        "CREATE TABLE data AS SELECT * FROM read_csv_auto(?, header=true, sample_size=-1)",
        [path],
    )


def _load_xlsx_duckdb(con: duckdb.DuckDBPyConnection, path: str) -> None:
    con.execute("INSTALL excel")
    con.execute("LOAD excel")
    con.execute("CREATE TABLE data AS SELECT * FROM read_xlsx(?)", [path])


def _load_xlsx_openpyxl(con: duckdb.DuckDBPyConnection, path: str) -> None:
    try:
        import openpyxl
    except ImportError as exc:
        raise LoadError(
            "Could not read XLSX with DuckDB's excel extension, and openpyxl is not installed. "
            "Install it with: pip install 'wils-duckask[xlsx]'"
        ) from exc

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        rows = sheet.iter_rows(values_only=True)
        try:
            header = next(rows)
        except StopIteration as exc:
            raise LoadError("XLSX sheet is empty.") from exc
        columns = [
            str(cell).strip() if cell is not None and str(cell).strip() else f"column_{i+1}"
            for i, cell in enumerate(header)
        ]
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(columns)
        for row in rows:
            values = list(row) if row is not None else []
            if len(values) < len(columns):
                values.extend([None] * (len(columns) - len(values)))
            writer.writerow(["" if v is None else v for v in values[: len(columns)]])
    finally:
        workbook.close()

    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as tmp:
        tmp.write(buffer.getvalue())
        tmp_path = tmp.name
    try:
        _load_csv_path(con, tmp_path)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _table_csv(con: duckdb.DuckDBPyConnection) -> str:
    rows = con.execute("SELECT * FROM data").fetchall()
    columns = [d[0] for d in con.description]
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    return buffer.getvalue()


def load_source(source: str) -> tuple[duckdb.DuckDBPyConnection, str, str]:
    """Return (connection, display name, text used for full-file token counts)."""
    con = _connect()
    display = source
    sheets_url = google_sheets_csv_url(source) if is_url(source) else None
    fetch_url = sheets_url or (source if is_url(source) else None)

    tmp_path: str | None = None
    try:
        if fetch_url:
            raw = _download(fetch_url)
            suffix = ".csv" if sheets_url or _suffix(fetch_url) in {"", ".csv", ".txt"} else _suffix(fetch_url)
            if suffix in {".xlsx", ".xlsm"}:
                with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                    tmp.write(raw)
                    tmp_path = tmp.name
                try:
                    _load_xlsx_duckdb(con, tmp_path)
                except Exception:
                    con.close()
                    con = _connect()
                    _load_xlsx_openpyxl(con, tmp_path)
                text = _table_csv(con)
            else:
                text = _decode_text(raw)
                with tempfile.NamedTemporaryFile(
                    "w", suffix=".csv", delete=False, encoding="utf-8"
                ) as tmp:
                    tmp.write(text)
                    tmp_path = tmp.name
                _load_csv_path(con, tmp_path)
            return con, display, text

        path = Path(source).expanduser()
        if not path.exists():
            raise LoadError(f"File not found: {source}")
        suffix = path.suffix.lower()
        if suffix in {".xlsx", ".xlsm"}:
            try:
                _load_xlsx_duckdb(con, str(path))
            except Exception:
                con.close()
                con = _connect()
                _load_xlsx_openpyxl(con, str(path))
            text = _table_csv(con)
            return con, str(path), text

        raw = path.read_bytes()
        text = _decode_text(raw)
        _load_csv_path(con, str(path))
        return con, str(path), text
    except LoadError:
        con.close()
        raise
    except Exception as exc:
        con.close()
        raise LoadError(f"Could not load {source}: {exc}") from exc
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)
