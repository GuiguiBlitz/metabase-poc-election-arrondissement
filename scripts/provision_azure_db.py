#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["psycopg2-binary"]
# ///
"""
One-time provisioning of Azure PostgreSQL for metabase-poc.
Creates metabase_app user, schema, loads data.

Usage:
  PG_APP_PASS=<pass> PG_PWD_AZURE_ORANGE=<admin_pass> uv run --script scripts/provision_azure_db.py
"""
import os, sys, csv
from pathlib import Path
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

ROOT = Path(__file__).parent.parent
GENERATED_CSV = ROOT / "csv_generated" / "candidats_results.csv"
BUREAUVOTE_CSV = ROOT / "data" / "bureauvote.csv"

PG_HOST     = os.environ.get("PG_HOST", "your-server.postgres.database.azure.com")
PG_DB       = "elections"
ADMIN_USER  = os.environ.get("PG_ADMIN_USER", "pgadmin")
ADMIN_PASS  = os.environ["PG_PWD_AZURE_ORANGE"]
APP_USER    = "metabase_app"
APP_PASS    = os.environ["PG_APP_PASS"]

def connect(user, password, dbname="postgres"):
    return psycopg2.connect(
        host=PG_HOST, port=5432, dbname=dbname,
        user=user, password=password, sslmode="require"
    )

def copy_csv(cur, table, filepath, delimiter=","):
    with open(filepath, "r", encoding="utf-8-sig") as f:
        cur.copy_expert(
            f"COPY {table} FROM STDIN WITH (FORMAT CSV, HEADER, DELIMITER '{delimiter}')", f
        )

print(f"[1/6] Creating user '{APP_USER}'...")
with connect(ADMIN_USER, ADMIN_PASS) as conn:
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_USER,))
        if cur.fetchone():
            cur.execute(sql.SQL("ALTER ROLE {} WITH PASSWORD %s").format(sql.Identifier(APP_USER)), (APP_PASS,))
            print(f"   Updated password for existing user.")
        else:
            cur.execute(sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD %s").format(sql.Identifier(APP_USER)), (APP_PASS,))
            print(f"   Created.")

print(f"[2/6] Granting CONNECT on database '{PG_DB}'...")
with connect(ADMIN_USER, ADMIN_PASS) as conn:
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    with conn.cursor() as cur:
        cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(PG_DB), sql.Identifier(APP_USER)))

print("[3/6] Creating schema...")
with connect(ADMIN_USER, ADMIN_PASS, PG_DB) as conn:
    with conn.cursor() as cur:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS candidats_results (
            id_election TEXT, id_brut_miom TEXT, code_departement TEXT,
            code_commune TEXT, code_bv TEXT, no_panneau INTEGER, voix INTEGER,
            ratio_voix_inscrits NUMERIC, ratio_voix_exprimes NUMERIC,
            nuance TEXT, sexe TEXT, nom TEXT, prenom TEXT, liste TEXT,
            libelle_abrege_liste TEXT, libelle_etendu_liste TEXT,
            nom_tete_liste TEXT, binome TEXT
        );
        CREATE TABLE IF NOT EXISTS bureauvote (
            fid TEXT, uid TEXT, nom TEXT, num INTEGER, adresse TEXT,
            codepost TEXT, commune TEXT, code_insee TEXT, infoloc TEXT,
            circ_met TEXT, codereg TEXT, acceshan TEXT, type TEXT,
            datemaj DATE, gid INTEGER, the_geom TEXT
        );
        CREATE TABLE IF NOT EXISTS nuances (
            code VARCHAR(10) PRIMARY KEY, libelle TEXT NOT NULL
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
        GRANT USAGE ON SCHEMA public TO metabase_app;
        GRANT SELECT ON ALL TABLES IN SCHEMA public TO metabase_app;
        ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO metabase_app;
        """)
    conn.commit()

print(f"[4/6] Loading candidats_results from {GENERATED_CSV}...")
with connect(ADMIN_USER, ADMIN_PASS, PG_DB) as conn:
    with conn.cursor() as cur:
        cur.execute("TRUNCATE candidats_results")
        copy_csv(cur, "candidats_results", GENERATED_CSV, delimiter=";")
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM candidats_results")
        print(f"   {cur.fetchone()[0]} rows loaded.")

print(f"[5/6] Loading bureauvote from {BUREAUVOTE_CSV}...")
with connect(ADMIN_USER, ADMIN_PASS, PG_DB) as conn:
    with conn.cursor() as cur:
        cur.execute("TRUNCATE bureauvote")
        copy_csv(cur, "bureauvote", BUREAUVOTE_CSV, delimiter=",")
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM bureauvote")
        print(f"   {cur.fetchone()[0]} rows loaded.")

print(f"[6/6] Verifying metabase_app access...")
with connect(APP_USER, APP_PASS, PG_DB) as conn:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT 'candidats_results', COUNT(*) FROM candidats_results
            UNION ALL SELECT 'bureauvote', COUNT(*) FROM bureauvote
            UNION ALL SELECT 'nuances', COUNT(*) FROM nuances
        """)
        for row in cur.fetchall():
            print(f"   {row[0]}: {row[1]} rows")

print("\n✅ Done! Azure PostgreSQL provisioned successfully.")
