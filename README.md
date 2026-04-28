# Metabase – Elections Data Stack

A self-contained Docker Compose stack for exploring French elections data with [Metabase](https://www.metabase.com/) and [Adminer](https://www.adminer.org/).

## Data

```SQL
SELECT sum(c.voix) as voix, "id_election", "nuance" , "liste" , "libelle_abrege_liste", b.nom, b.adresse, b.codepost, b.commune ,b."the_geom"
FROM "candidats_results" c
LEFT JOIN "bureauvote" b on c."code_bv"::integer = b."num"
where code_departement = '69'
group by "id_election", "code_departement", "code_commune" , code_bv, c."nom" , prenom, "nuance" , "liste" , "libelle_abrege_liste", b.nom, b.adresse, b.codepost, b.commune ,b."the_geom"
LIMIT 200
```

```SQL
SELECT
  sum(c.voix) AS voix,
  "id_election",
  "nuance",
  "liste",
  "libelle_abrege_liste",
  b.nom,
  b.adresse,
  b.codepost,
  b.commune,
  b."the_geom"
FROM
  "candidats_results" c
  LEFT JOIN "bureauvote" b ON c."code_bv"::integer = b."num"
WHERE
  code_departement = '69' and  b.codepost in ({{Arrondissement}})
GROUP BY
  "id_election",
  "code_departement",
  "code_commune",
  code_bv,
  c."nom",
  prenom,
  "nuance",
  "liste",
  "libelle_abrege_liste",
  b.nom,
  b.adresse,
  b.codepost,
  b.commune,
  b."the_geom"
LIMIT
  200
```

## Services

| Service | URL | Description |
|---|---|---|
| Metabase | <http://localhost:3000> | BI & dashboards |
| Adminer | <http://localhost:8080> | SQL browser |
| PostgreSQL | localhost:5432 | Data warehouse |

## Quick Start

```bash
docker compose up -d
```

Both Metabase and Adminer are **fully pre-configured** on first boot — no manual setup required.

### Metabase credentials

| Field | Value |
|---|---|
| Email | `admin@metabase.local` |
| Password | `Admin1234!` |

The `Elections` database (PostgreSQL) is automatically registered as a data source.

### Adminer

Opens directly on the `elections` database — no login needed (local dev mode).

## Data

`candidats_results.csv` is loaded into the `elections` database at startup via `init/02_elections.sql`.

### Table: `candidats_results`

| Column | Description |
|---|---|
| `id_election` | Election identifier |
| `code_departement` / `code_commune` / `code_bv` | Geographic codes |
| `no_panneau` | Candidate panel number |
| `voix` | Raw vote count |
| `ratio_voix_inscrits` | Share of registered voters |
| `ratio_voix_exprimes` | Share of expressed votes |
| `nuance` | Political group code |
| `nom` / `prenom` | Candidate name |
| `liste` / `libelle_*` / `nom_tete_liste` | List metadata |
| `binome` | Binomial pairing |

## Architecture

```
docker compose up
       │
       ├── postgres (healthy)
       │       └── init/01_create_db.sh   # no-op (elections = POSTGRES_DB)
       │       └── init/02_elections.sql  # creates table + bulk-loads CSV
       │
       ├── metabase                       # H2 embedded app DB
       │       └── healthcheck: /api/health
       │
       ├── metabase-setup (runs once)
       │       └── creates admin account via API
       │       └── registers elections DB in Metabase
       │
       └── adminer                        # auto-login plugin mounted
```

Metabase uses its **embedded H2 database** for its own application state — PostgreSQL is used exclusively for elections data.

## Reset

To wipe all data and start fresh:

```bash
docker compose down -v && docker compose up -d
```
