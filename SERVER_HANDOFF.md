# AwareStock Server Handoff

## What this project is

AwareStock is an A-share event-driven dashboard inspired by PokieTicker.

Reference design:
- `https://github.com/owengetinfo-design/PokieTicker`

Core product shape:
- Stock page: K-line + event markers + right-side event panel
- Sector page: Shenwan sector strength and leaders
- Market page: major indexes + breadth + macro narrative

## What we are building

Current target is V1:
- local SQLite database
- end-of-day batch ingestion only
- no high-frequency realtime
- no sentiment API yet

Frozen design docs:
- [design_codex.md](/Volumes/humbleman/Fin_Self/AwareStock/design_codex.md)
- [design_gemini.md](/Volumes/humbleman/Fin_Self/AwareStock/design_gemini.md)
- [docs/data_design.md](/Volumes/humbleman/Fin_Self/AwareStock/docs/data_design.md)
- [docs/ops_log.md](/Volumes/humbleman/Fin_Self/AwareStock/docs/ops_log.md)

## Why move to the server

The current project path is on an SMB-mounted volume:
- `/Volumes/humbleman/Fin_Self/AwareStock`

That is a bad place for the primary SQLite database during ETL because:
- SQLite does many small writes
- SMB adds latency and instability
- long ingestion jobs become much slower

Preferred setup:
- run ETL on server local disk
- keep the SQLite primary DB on server local disk
- optionally sync artifacts back later

## Current assumptions

- sample universe first, full-market later
- V1 data horizon: 5 years
- later expansion to 10 years is supported
- sector/sample pool is already defined

## Server setup

Assume project path on server is something like:
- `/path/to/AwareStock`

Recommended environment:

```bash
conda create -n awarestock python=3.11 pandas pyyaml pip -y
conda run -n awarestock pip install tushare
export TUSHARE_TOKEN=your_token
```

Database location:
- keep it on server local disk, for example:
- `/path/to/AwareStock/data/awarestock.db`

## Existing files that matter

- `config/universe_v1.yaml`: sample stock/index universe
- `sql/init_schema.sql`: SQLite schema
- `scripts/init_db.py`: DB initialization
- `scripts/ingest_v1.py`: first ingestion script

## Important implementation note

For small curated universes, `ts_code + start_date + end_date` is acceptable.

For full-market historical ingestion, Tushare recommends:
- pull by `trade_date`
- not by looping all `ts_code`

So the intended direction is:
- V1 sample mode: by `ts_code`
- V2 market mode: by `trade_date`

## What Codex should do first on the server

1. Verify project files are present.
2. Create and use conda env `awarestock`.
3. Initialize SQLite from `sql/init_schema.sql`.
4. Run ingestion against server-local DB.
5. If ingestion is slow, split ETL into:
- base market data
- sector data
- events
6. Keep recording major decisions in `docs/ops_log.md`.

## Short prompt to resume work

Use this in the server terminal:

```text
Continue AwareStock. Read SERVER_HANDOFF.md, design_codex.md, and docs/data_design.md first. Use conda env awarestock. Keep SQLite on local disk, not SMB. Then initialize the DB and continue ingestion/ETL implementation from the current project state.
```
