from __future__ import annotations

import json
from pathlib import Path

import pytest
from openpyxl import Workbook

from duckask.cli import main
from duckask.loader import google_sheets_csv_url
from duckask.safety import UnsafeQueryError, ensure_readonly

FIXTURE = Path(__file__).parent / "fixtures" / "matches.csv"


def test_info_human(capsys):
    assert main(["info", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "Rows: 5" in out
    assert "HomeTeam" in out
    assert "Full file:" in out
    assert "tokens" in out
    assert "Alpha" in out


def test_info_json(capsys):
    assert main(["info", str(FIXTURE), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["rows"] == 5
    assert payload["full_file_tokens"] > 0
    names = [col["name"] for col in payload["columns"]]
    assert "HomeTeam" in names
    assert len(payload["sample"]) == 5


def test_sql_token_line_and_limit(capsys):
    query = "SELECT HomeTeam, COUNT(*) AS played FROM data GROUP BY HomeTeam ORDER BY played DESC, HomeTeam"
    assert main(["sql", str(FIXTURE), query, "--limit", "2"]) == 0
    out = capsys.readouterr().out
    assert "HomeTeam" in out
    assert "Full file:" in out
    assert "This answer:" in out
    assert "Saved:" in out
    assert "showing 2 rows" in out


def test_sql_json(capsys):
    query = "SELECT HomeTeam FROM data WHERE FTR = 'H' ORDER BY HomeTeam"
    assert main(["sql", str(FIXTURE), query, "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["row_count"] >= 1
    assert payload["answer_tokens"] > 0
    assert payload["full_file_tokens"] > payload["answer_tokens"]
    assert "Saved:" in payload["token_line"]


def test_sql_refuses_writes(capsys):
    code = main(["sql", str(FIXTURE), "DELETE FROM data"])
    assert code == 2
    err = capsys.readouterr().err
    assert "Read-only" in err


def test_check_flags_vague_words(capsys):
    assert main(["check", "Which team is the best and has the most wins?"]) == 0
    out = capsys.readouterr().out
    assert "best" in out
    assert "most" in out
    assert "Define the metric" in out


def test_check_json_clean_question(capsys):
    assert main(["check", "How many matches finished 1-0?", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["vague_words"] == []


def test_sql_warns_on_vague_words(capsys):
    query = "SELECT HomeTeam FROM data ORDER BY FTHG DESC LIMIT 1"
    # SQL itself has no vague words; warning is based on the SQL text.
    assert main(["sql", str(FIXTURE), query]) == 0
    err = capsys.readouterr().err
    assert "Vague wording" not in err

    query = "SELECT 'most' AS label, HomeTeam FROM data LIMIT 1"
    assert main(["sql", str(FIXTURE), query]) == 0
    err = capsys.readouterr().err
    assert "most" in err


def test_xlsx_roundtrip(tmp_path, capsys):
    path = tmp_path / "matches.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["team", "points"])
    sheet.append(["Alpha", 10])
    sheet.append(["Beta", 7])
    workbook.save(path)

    assert main(["info", str(path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["rows"] == 2
    names = [col["name"] for col in payload["columns"]]
    assert names == ["team", "points"]


def test_google_sheets_url_rewrite():
    url = "https://docs.google.com/spreadsheets/d/abc123/edit#gid=42"
    assert google_sheets_csv_url(url) == (
        "https://docs.google.com/spreadsheets/d/abc123/export?format=csv&gid=42"
    )


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM data",
        "WITH wins AS (SELECT * FROM data WHERE FTR = 'H') SELECT COUNT(*) FROM wins",
        "SELECT HomeTeam FROM data WHERE HomeTeam = 'DROP'",
    ],
)
def test_safe_sql_allowed(sql):
    assert ensure_readonly(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM data",
        "INSERT INTO data VALUES (1)",
        "DROP TABLE data",
        "SELECT * FROM data; DELETE FROM data",
        "COPY data TO 'out.csv'",
        "SELECT * INTO backup FROM data",
    ],
)
def test_unsafe_sql_refused(sql):
    with pytest.raises(UnsafeQueryError):
        ensure_readonly(sql)
