#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pandas"]
# ///
"""
Unpivot tour1.csv and tour2.csv (wide format, 1 row per BV) into the
normalized schema (1 row per candidate per BV) and write the result.

Env vars:
  INPUT_DIR   directory containing tour1.csv and tour2.csv
              (default: parent of this script)
  OUTPUT_FILE full path for the output CSV
              (default: <INPUT_DIR>/candidats_results.csv)
"""
import os
import re
import sys
from pathlib import Path

import pandas as pd

BASE      = Path(__file__).parent.parent
INPUT_DIR = Path(os.getenv("INPUT_DIR", str(BASE)))

HEADER = [
    'id_election', 'id_brut_miom', 'code_departement', 'code_commune', 'code_bv',
    'no_panneau', 'voix', 'ratio_voix_inscrits', 'ratio_voix_exprimes',
    'nuance', 'sexe', 'nom', 'prenom', 'liste',
    'libelle_abrege_liste', 'libelle_etendu_liste',
    'nom_tete_liste', 'binome',
]


def parse_pct(series: pd.Series) -> pd.Series:
    """'19,79%' -> 19.79"""
    return (
        series.astype(str)
        .str.strip()
        .str.rstrip('%')
        .str.replace(',', '.', regex=False)
        .replace('', float('nan'))
        .pipe(pd.to_numeric, errors='coerce')
    )


def extract_commune(code_secteur: pd.Series) -> pd.Series:
    """'13055SR01' -> '13055'"""
    return code_secteur.str[:5]


def participation_rows(df: pd.DataFrame, id_election: str) -> pd.DataFrame:
    """
    Build 3 synthetic rows per bureau for Abstentions, Blancs, Nuls
    so they appear as nuances in all existing queries.
    """
    code_comm = extract_commune(df['Code secteur'].str.strip())
    code_bv   = df['Code BV'].str.strip()
    base = {
        'id_election':          id_election,
        'id_brut_miom':         code_comm + '_' + code_bv,
        'code_departement':     df['Code département'].str.strip(),
        'code_commune':         code_comm,
        'code_bv':              code_bv,
        'no_panneau':           None,
        'ratio_voix_inscrits':  None,
        'ratio_voix_exprimes':  None,
        'sexe':                 '',
        'nom':                  '',
        'prenom':               '',
        'liste':                '',
        'nom_tete_liste':       '',
        'binome':               '',
    }
    slots = [
        ('ABST',  'Abstentions',    'Abstentions',        df['Abstentions']),
        ('BLANC', 'Blancs',         'Bulletins blancs',   df['Blancs']),
        ('NUL',   'Nuls',           'Bulletins nuls',     df['Nuls']),
    ]
    parts = []
    for nuance, abrege, etendu, voix_series in slots:
        row = {**base}
        row['nuance']               = nuance
        row['libelle_abrege_liste'] = abrege
        row['libelle_etendu_liste'] = etendu
        row['voix']                 = pd.to_numeric(voix_series, errors='coerce')
        parts.append(pd.DataFrame(row))
    result = pd.concat(parts, ignore_index=True)
    print(f"  {id_election}: {len(result)} participation rows", file=sys.stderr)
    return result


def process_file(path: Path, id_election: str) -> pd.DataFrame:
    df = pd.read_csv(path, sep=';', dtype=str, encoding='utf-8-sig')

    # Detect max candidate slot
    max_n = max(
        int(m.group())
        for col in df.columns
        if (m := re.search(r'\d+$', col))
    )

    chunks = []
    for n in range(1, max_n + 1):
        # Use Nuance liste as the presence indicator — tour1 has no candidate names
        nuance_col = f'Nuance liste {n}'
        if nuance_col not in df.columns:
            continue

        chunk = df[df[nuance_col].notna() & (df[nuance_col].str.strip() != '')].copy()
        if chunk.empty:
            continue

        code_comm = extract_commune(chunk['Code secteur'].str.strip())
        code_bv   = chunk['Code BV'].str.strip()

        out = pd.DataFrame({
            'id_election':          id_election,
            'id_brut_miom':         code_comm + '_' + code_bv,
            'code_departement':     chunk['Code département'].str.strip(),
            'code_commune':         code_comm,
            'code_bv':              code_bv,
            'no_panneau':           pd.to_numeric(chunk[f'Numéro de panneau {n}'], errors='coerce'),
            'voix':                 pd.to_numeric(chunk[f'Voix {n}'], errors='coerce'),
            'ratio_voix_inscrits':  parse_pct(chunk[f'% Voix/inscrits {n}']),
            'ratio_voix_exprimes':  parse_pct(chunk[f'% Voix/exprimés {n}']),
            'nuance':               chunk[f'Nuance liste {n}'].str.strip(),
            'sexe':                 chunk[f'Sexe candidat {n}'].str.strip(),
            'nom':                  chunk.get(f'Nom candidat {n}', pd.Series('', index=chunk.index)).str.strip().fillna(''),
            'prenom':               chunk.get(f'Prénom candidat {n}', pd.Series('', index=chunk.index)).str.strip().fillna(''),
            'liste':                '',
            'libelle_abrege_liste': chunk[f'Libellé abrégé de liste {n}'].str.strip(),
            'libelle_etendu_liste': chunk[f'Libellé de liste {n}'].str.strip(),
            'nom_tete_liste':       '',
            'binome':               '',
        })
        chunks.append(out)

    result = pd.concat(chunks, ignore_index=True)
    print(f"  {path.name}: {len(result)} rows", file=sys.stderr)
    return result


def load_file(path: Path, id_election: str) -> pd.DataFrame:
    df_raw = pd.read_csv(path, sep=';', dtype=str, encoding='utf-8-sig')
    return pd.concat([
        process_file(path, id_election),
        participation_rows(df_raw, id_election),
    ], ignore_index=True)

out_path = Path(os.getenv("OUTPUT_FILE", str(INPUT_DIR / 'candidats_results.csv')))

if out_path.exists():
    print(f"Output already exists at {out_path}, skipping transform.", file=sys.stderr)
    sys.exit(0)

frames = [
    load_file(INPUT_DIR / 'tour1.csv', '2026_muni_t1'),
    load_file(INPUT_DIR / 'tour2.csv', '2026_muni_t2'),
]

out_path.parent.mkdir(parents=True, exist_ok=True)
combined = pd.concat(frames, ignore_index=True)[HEADER]
combined = combined[combined['code_departement'] == '69']
combined.to_csv(out_path, sep=';', index=False)
print(f"Written {len(combined)} total rows to {out_path}", file=sys.stderr)
