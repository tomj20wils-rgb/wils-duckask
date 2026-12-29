# wils-duckask

Any job is easy with the right tools.

Big spreadsheet. Tiny question. Stop feeding the whole file to a bot.

`duckask` is a small free CLI from [WILS](https://wilshq.com) (Tom Wilson, [@TomWils_on](https://x.com/TomWils_on)). It lets people and AI bots ask questions of chunky CSV, XLSX and Google Sheets files without loading the lot into a model. DuckDB does the sums. You (or the bot) only read the answer.

MIT licensed. Built on [DuckDB](https://duckdb.org) (also MIT). DuckDB is a dependency, not a vendored copy.

![duckask demo: info on the football CSV, then the half-time leads query](docs/demo.gif)

## Why bother

A model that reads a whole sheet pays for every cell. A model that runs SQL pays for the question and the handful of rows that come back.

Demo file: English league results from [football-data.co.uk](https://www.football-data.co.uk/englandm.php), seasons 1993/94 through 2026/27 so far, Premier League down to League Two, combined into one CSV.

| | |
|---|---|
| Rows | 67,848 |
| Full file (`o200k_base`) | **1,965,333 tokens** |
| Half-time leads answer | **74 tokens** |
| Saved | **99.996%** |

That is the whole trick. Same file, same question, far fewer tokens.

## Install

Python 3.10+.

```bash
pip install .
```

Or with uv:

```bash
uv tool install .
```

From a clone:

```bash
git clone https://github.com/tomj20wils-rgb/wils-duckask.git
cd wils-duckask
pip install .
```

XLSX usually works through DuckDB's excel extension. If that is unavailable:

```bash
pip install '.[xlsx]'
```

## Usage

The table is always called `data`. Queries are read-only: `SELECT` or `WITH` only.

### `duckask info`

Columns, types, row count, a 5-row sample, and what the whole file would cost in tokens (`tiktoken` `o200k_base`).

```bash
python examples/get_football_data.py
duckask info examples/data/england_leagues.csv
```

On the demo file that prints **67,848** rows and **1,965,333** tokens.

### `duckask sql`

```bash
duckask sql examples/data/england_leagues.csv "
WITH leads AS (
  SELECT HomeTeam AS team FROM data WHERE HTR = 'H' AND FTR <> 'H'
  UNION ALL
  SELECT AwayTeam AS team FROM data WHERE HTR = 'A' AND FTR <> 'A'
)
SELECT team, COUNT(*) AS blown_leads
FROM leads
GROUP BY team
ORDER BY blown_leads DESC, team
" --limit 10
```

Measured answer on that file:

```
team            blown_leads
Barnsley        118
Colchester      114
Sheffield Weds  114
Bradford        109
Southampton     107
Northampton     106
QPR             106
Rotherham       106
Coventry        105
Preston         104

Full file: 1965333 tokens | This answer: 74 tokens | Saved: 99.996%
```

"Blown" here means: leading at half time, then failing to win. Early seasons in this archive often have no half-time score (10,681 of the 67,848 rows). Those matches cannot blow a lead we cannot see, so they are left out of the count. 57,167 matches do have a half-time result.

Default output is 20 rows. Raise it with `--limit`.

### Vague questions

Words like biggest, best, top, most, largest and worst are doing no work until you name the metric.

```bash
duckask check "which teams have thrown away the most half-time leads"
```

`sql` mode prints the same warning if those words appear in the query text. No AI calls inside the tool. It just nags, honestly.

### `--json`

Bots should use `--json`.

```bash
duckask info examples/data/england_leagues.csv --json
duckask sql examples/data/england_leagues.csv "SELECT COUNT(*) AS matches FROM data" --json
duckask check "who is the best team?" --json
```

### Files it reads

- CSV
- XLSX
- Google Sheets CSV export URLs (`https://docs.google.com/spreadsheets/d/<id>/edit...`)

## Using it from a Grok bot

Tell the bot:

1. Run `duckask info <file>` first.
2. Write SQL against the table `data`.
3. Run `duckask sql <file> "<SQL>" --json`.
4. Only read the answer. Do not ask for the whole sheet.

If the question says "best" or "most", make the bot define the metric before it queries.

## Credits

- [DuckDB](https://duckdb.org) — the engine. MIT licence. Thank you.
- Football results from [football-data.co.uk](https://www.football-data.co.uk/). Free historical CSVs, used here as a demo. Check their notes before you build a religion on the numbers.
- A nod to Jordan Rafealov's video [9 GitHub Repos That Cut Grok Bot Usage by 98.7%](https://youtu.be/ow6x3pdwydA). Same idea: stop posting the whole haystack when you only needed the needle.

## Licence

MIT. Copyright Tom Wilson (WILS) 2026.
