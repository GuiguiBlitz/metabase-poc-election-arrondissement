#!/bin/bash
# One-time initialization of Azure Database for PostgreSQL Flexible Server.
# Run this locally once. Requires: psql, uv (for transform_csvs.py).
#
# Usage:
#   PG_HOST=myserver.postgres.database.azure.com \
#   PG_USER=metabase \
#   PG_PASSWORD=<password> \
#   ./scripts/init_azure_db.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

PG_HOST="${PG_HOST:-localhost}"
PG_PORT="${PG_PORT:-5432}"
PG_DB="${PG_DB:-elections}"
PG_USER="${PG_USER:-metabase}"
PG_PASSWORD="${PG_PASSWORD:?PG_PASSWORD is required}"
SSLMODE="${SSLMODE:-require}"  # Azure Flexible Server requires SSL

export PGPASSWORD="$PG_PASSWORD"
PSQL="psql -h $PG_HOST -p $PG_PORT -U $PG_USER --no-password -v ON_ERROR_STOP=1"

echo "[init] Step 1: Generating Lyon-only CSV from tour1/tour2..."
cd "$ROOT_DIR"
uv run --script scripts/transform_csvs.py

GENERATED_CSV="$ROOT_DIR/csv_generated/candidats_results.csv"
BUREAUVOTE_CSV="$ROOT_DIR/data/bureauvote.csv"

if [ ! -f "$GENERATED_CSV" ]; then
  echo "[init] ERROR: $GENERATED_CSV not found after transform. Aborting."
  exit 1
fi

echo "[init] Step 2: Creating database if it doesn't exist..."
$PSQL "sslmode=$SSLMODE" -d postgres -c "CREATE DATABASE $PG_DB;" 2>/dev/null || echo "[init] Database already exists, continuing."

echo "[init] Step 3: Creating schema..."
$PSQL "sslmode=$SSLMODE" -d "$PG_DB" <<'SQL'
CREATE TABLE IF NOT EXISTS candidats_results (
    id_election             TEXT,
    id_brut_miom            TEXT,
    code_departement        TEXT,
    code_commune            TEXT,
    code_bv                 TEXT,
    no_panneau              INTEGER,
    voix                    INTEGER,
    ratio_voix_inscrits     NUMERIC,
    ratio_voix_exprimes     NUMERIC,
    nuance                  TEXT,
    sexe                    TEXT,
    nom                     TEXT,
    prenom                  TEXT,
    liste                   TEXT,
    libelle_abrege_liste    TEXT,
    libelle_etendu_liste    TEXT,
    nom_tete_liste          TEXT,
    binome                  TEXT
);

CREATE TABLE IF NOT EXISTS bureauvote (
    fid         TEXT,
    uid         TEXT,
    nom         TEXT,
    num         INTEGER,
    adresse     TEXT,
    codepost    TEXT,
    commune     TEXT,
    code_insee  TEXT,
    infoloc     TEXT,
    circ_met    TEXT,
    codereg     TEXT,
    acceshan    TEXT,
    type        TEXT,
    datemaj     DATE,
    gid         INTEGER,
    the_geom    TEXT
);

CREATE TABLE IF NOT EXISTS nuances (
    code    VARCHAR(10) PRIMARY KEY,
    libelle TEXT NOT NULL
);

INSERT INTO nuances (code, libelle) VALUES
  ('LEXG',  'Extrême gauche'),
  ('LCOM',  'Parti communiste français'),
  ('LFI',   'La France insoumise'),
  ('LSOC',  'Parti socialiste'),
  ('LRDG',  'Parti radical de gauche'),
  ('LDVG',  'Divers gauche'),
  ('LUG',   'Union de la gauche'),
  ('LVEC',  'Europe Ecologie-Les Verts'),
  ('LECO',  'Ecologiste'),
  ('LDIV',  'Divers'),
  ('LREG',  'Régionaliste'),
  ('LGJ',   'Gilets jaunes'),
  ('LREM',  'La République en marche'),
  ('LMDM',  'Modem'),
  ('LUDI',  'Union des Démocrates et Indépendants'),
  ('LUC',   'Union du centre'),
  ('LDVC',  'Divers centre'),
  ('LLR',   'Les Républicains'),
  ('LUD',   'Union de la droite'),
  ('LDVD',  'Divers droite'),
  ('LDLF',  'Debout la France'),
  ('LRN',   'Rassemblement National'),
  ('LEXD',  'Extrême droite'),
  ('LNC',   'Non Communiqué'),
  ('ABST',  'Abstentions'),
  ('BLANC', 'Bulletins blancs'),
  ('NUL',   'Bulletins nuls')
ON CONFLICT (code) DO NOTHING;
SQL

echo "[init] Step 4: Loading candidats_results ($(wc -l < "$GENERATED_CSV") lines)..."
$PSQL "sslmode=$SSLMODE" -d "$PG_DB" -c "TRUNCATE candidats_results;" 2>/dev/null || true
$PSQL "sslmode=$SSLMODE" -d "$PG_DB" -c "\copy candidats_results FROM STDIN DELIMITER ';' CSV HEADER;" < "$GENERATED_CSV"

echo "[init] Step 5: Loading bureauvote ($(wc -l < "$BUREAUVOTE_CSV") lines)..."
$PSQL "sslmode=$SSLMODE" -d "$PG_DB" -c "TRUNCATE bureauvote;" 2>/dev/null || true
$PSQL "sslmode=$SSLMODE" -d "$PG_DB" -c "\copy bureauvote FROM STDIN DELIMITER ',' CSV HEADER;" < "$BUREAUVOTE_CSV"

echo "[init] Verifying row counts..."
$PSQL "sslmode=$SSLMODE" -d "$PG_DB" -c "SELECT 'candidats_results' AS table, COUNT(*) FROM candidats_results UNION ALL SELECT 'bureauvote', COUNT(*) FROM bureauvote UNION ALL SELECT 'nuances', COUNT(*) FROM nuances;"

echo "[init] Done! Azure PostgreSQL initialized."
