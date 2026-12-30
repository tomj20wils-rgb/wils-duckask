#!/usr/bin/env python3
"""Download English league results from football-data.co.uk and combine them.

Writes examples/data/england_leagues.csv. Data files are not committed.
Source: https://www.football-data.co.uk/englandm.php
"""

from __future__ import annotations

import csv
import io
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://football-data.co.uk/mmz4281/{season}/{div}.csv"
DIVS = ("E0", "E1", "E2", "E3")  # Premier League through League Two
# 1993/94 through 2026/27. Missing files are skipped.
SEASONS = [f"{year:02d}{(year + 1) % 100:02d}" for year in range(93, 100)]
SEASONS += [f"{year:02d}{(year + 1) % 100:02d}" for year in range(0, 27)]

OUT = Path(__file__).resolve().parent / "data" / "england_leagues.csv"
USER_AGENT = "wils-duckask-example/0.1 (+https://wilshq.com)"

# Keep the columns that matter for results questions. Extra odds columns
# change from season to season and make a messy union.
KEEP = [
    "Season",
    "Div",
    "Date",
    "HomeTeam",
    "AwayTeam",
    "FTHG",
    "FTAG",
    "FTR",
    "HTHG",
    "HTAG",
    "HTR",
]


def fetch(url: str) -> str | None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    except urllib.error.URLError:
        return None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def season_label(code: str) -> str:
    start = int(code[:2])
    century = 1900 if start >= 93 else 2000
    return f"{century + start}/{code[2:]}"


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str]] = []
    files = 0
    for season in SEASONS:
        for div in DIVS:
            url = BASE.format(season=season, div=div)
            text = fetch(url)
            if not text or "HomeTeam" not in text.splitlines()[0]:
                print(f"skip {season} {div}", file=sys.stderr)
                continue
            reader = csv.DictReader(io.StringIO(text))
            count = 0
            for raw in reader:
                if not raw.get("HomeTeam") or not raw.get("AwayTeam"):
                    continue
                item = {key: (raw.get(key) or "").strip() for key in KEEP if key != "Season"}
                item["Season"] = season_label(season)
                rows.append(item)
                count += 1
            files += 1
            print(f"got  {season} {div}: {count} rows", file=sys.stderr)

    if not rows:
        print("No rows downloaded.", file=sys.stderr)
        return 1

    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=KEEP)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows from {files} files to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
