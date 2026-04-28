# AGENTS.md

## Stack

- **PostgreSQL 16** – stores elections data in the `elections` database
  - User/password: `metabase` / `metabase`
  - Main table: `candidats_results` (~16K rows, generated at startup from `tour1.csv` + `tour2.csv`)
- **Metabase** (latest) – BI tool on port 3000, uses embedded H2 for its own state
  - Admin: `admin@metabase.local` / `Admin1234!`
  - `Elections` database pre-registered as a data source
- **Adminer** – SQL browser on port 8080, auto-logged in to `elections`
- **metabase-setup** – one-shot Alpine container; calls Metabase API on first boot to create the admin account and register the DB. Idempotent.

## Key files

| Path | Purpose |
|---|---|
| `docker-compose.yml` | Full stack definition |
| `init/02_elections.sql` | Schema + COPY from generated CSV |
| `adminer/index.php` | Adminer auto-login plugin |
| `metabase-setup/setup.sh` | Metabase first-run API script |
| `scripts/transform_csvs.py` | Unpivots tour1/tour2 → normalized CSV (run by `transform` service) |
| `scripts/create_dashboard.py` | Creates Metabase dashboards via API (run by `dashboard-setup` service) |
| `data/tour1.csv` | Source data — Tour 1, wide format (mounted read-only at `/data/`) |
| `data/tour2.csv` | Source data — Tour 2, wide format (mounted read-only at `/data/`) |
| `data/bureauvote.csv` | Bureau de vote reference data (mounted read-only at `/data/`) |

## Rules

- Do not add a separate PostgreSQL database for Metabase — it uses H2.
- `metabase-setup/setup.sh` must remain idempotent (checks before acting).
- The Adminer `index.php` bypasses login — for local dev only, never expose publicly.
