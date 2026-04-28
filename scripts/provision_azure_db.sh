#!/bin/bash
# One-time provisioning: creates metabase_app user, loads data.
# Requires: psql, uv — run in a terminal where $PG_PWD_AZURE_ORANGE is set.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

PG_HOST="${PG_HOST:?PG_HOST is required — e.g. your-server.postgres.database.azure.com}"
PG_DB="elections"
PG_ADMIN_USER="${PG_ADMIN_USER:-pgadmin}"
PG_ADMIN_PASS="${PG_PWD_AZURE_ORANGE:?PG_PWD_AZURE_ORANGE is required}"

# Read generated app credentials
PG_APP_USER="metabase_app"
PG_APP_PASS="${PG_APP_PASS:?PG_APP_PASS is required — copy from metabase-poc-credentials.txt}"

export PGPASSWORD="$PG_ADMIN_PASS"
PSQL="psql -h $PG_HOST -U $PG_ADMIN_USER -d $PG_DB --no-password -v ON_ERROR_STOP=1 sslmode=require"

echo "[provision] Step 1: Creating metabase_app user..."
psql -h "$PG_HOST" -U "$PG_ADMIN_USER" -d postgres --no-password sslmode=require -v ON_ERROR_STOP=1 <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$PG_APP_USER') THEN
    CREATE ROLE $PG_APP_USER WITH LOGIN PASSWORD '$PG_APP_PASS';
  ELSE
    ALTER ROLE $PG_APP_USER WITH PASSWORD '$PG_APP_PASS';
  END IF;
END
\$\$;
SQL

echo "[provision] Step 2: Creating schema + granting privileges..."
$PSQL <<SQL
GRANT CONNECT ON DATABASE $PG_DB TO $PG_APP_USER;
GRANT USAGE ON SCHEMA public TO $PG_APP_USER;
SQL

echo "[provision] Step 3: Generating Lyon-only CSV..."
cd "$ROOT_DIR"
rm -f csv_generated/candidats_results.csv
uv run --script scripts/transform_csvs.py

echo "[provision] Step 4: Loading schema + data..."
psql -h "$PG_HOST" -U "$PG_ADMIN_USER" -d "$PG_DB" --no-password sslmode=require -v ON_ERROR_STOP=1 <<'SQL'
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
    fid TEXT, uid TEXT, nom TEXT, num INTEGER, adresse TEXT,
    codepost TEXT, commune TEXT, code_insee TEXT, infoloc TEXT,
    circ_met TEXT, codereg TEXT, acceshan TEXT, type TEXT,
    datemaj DATE, gid INTEGER, the_geom TEXT
);
CREATE TABLE IF NOT EXISTS nuances (
    code    VARCHAR(10) PRIMARY KEY,
    libelle TEXT NOT NULL
);
INSERT INTO nuances (code, libelle) VALUES
  ('LEXG','Extrême gauche'),('LCOM','Parti communiste français'),
  ('LFI','La France insoumise'),('LSOC','Parti socialiste'),
  ('LRDG','Parti radical de gauche'),('LDVG','Divers gauche'),
  ('LUG','Union de la gauche'),('LVEC','Europe Ecologie-Les Verts'),
  ('LECO','Ecologiste'),('LDIV','Divers'),('LREG','Régionaliste'),
  ('LGJ','Gilets jaunes'),('LREM','La République en marche'),
  ('LMDM','Modem'),('LUDI','Union des Démocrates et Indépendants'),
  ('LUC','Union du centre'),('LDVC','Divers centre'),
  ('LLR','Les Républicains'),('LUD','Union de la droite'),
  ('LDVD','Divers droite'),('LDLF','Debout la France'),
  ('LRN','Rassemblement National'),('LEXD','Extrême droite'),
  ('LNC','Non Communiqué'),('ABST','Abstentions'),
  ('BLANC','Bulletins blancs'),('NUL','Bulletins nuls')
ON CONFLICT (code) DO NOTHING;
SQL

echo "[provision] Step 5: Loading candidats_results via STDIN..."
psql -h "$PG_HOST" -U "$PG_ADMIN_USER" -d "$PG_DB" --no-password sslmode=require \
  -c "TRUNCATE candidats_results;" \
  -c "\copy candidats_results FROM STDIN DELIMITER ';' CSV HEADER;" \
  < "$ROOT_DIR/csv_generated/candidats_results.csv"

echo "[provision] Step 6: Loading bureauvote via STDIN..."
psql -h "$PG_HOST" -U "$PG_ADMIN_USER" -d "$PG_DB" --no-password sslmode=require \
  -c "TRUNCATE bureauvote;" \
  -c "\copy bureauvote FROM STDIN DELIMITER ',' CSV HEADER;" \
  < "$ROOT_DIR/data/bureauvote.csv"

echo "[provision] Step 7: Granting table privileges to $PG_APP_USER..."
$PSQL <<SQL
GRANT SELECT ON ALL TABLES IN SCHEMA public TO $PG_APP_USER;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO $PG_APP_USER;
SQL

echo "[provision] Done. Verifying..."
PGPASSWORD="$PG_APP_PASS" psql -h "$PG_HOST" -U "$PG_APP_USER" -d "$PG_DB" sslmode=require \
  -c "SELECT 'candidats_results' AS tbl, COUNT(*) FROM candidats_results UNION ALL SELECT 'bureauvote', COUNT(*) FROM bureauvote UNION ALL SELECT 'nuances', COUNT(*) FROM nuances;"
echo "[provision] metabase_app user verified OK."
