#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["requests"]
# ///
"""
Create two Metabase dashboards for election results analysis.
  1. Vue globale     — bar charts + nuance legend, optional codepost dropdown
  2. Détail par bureau — votes per bureau number + nuance legend + bureau reference table, required codepost dropdown
Always deletes and recreates dashboards with these names.
"""
import os, sys, time, uuid, requests

BASE     = os.getenv("METABASE_URL", "http://metabase:3000") + "/api"
EMAIL    = os.getenv("MB_ADMIN_EMAIL",    "admin@metabase.local")
PASSWORD = os.getenv("MB_ADMIN_PASSWORD", "Admin1234!")

DASH1_NAME = "Résultats élections 2026 — Vue globale"
DASH2_NAME = "Résultats élections 2026 — Détail par bureau"
CODEPOST_VALUES = ["69001","69002","69003","69004","69005","69006","69007","69008","69009"]

# ── Auth ──────────────────────────────────────────────────────────────────────
r = requests.post(f"{BASE}/session", json={"username": EMAIL, "password": PASSWORD})
r.raise_for_status()
TOKEN = r.json()["id"]
H = {"X-Metabase-Session": TOKEN, "Content-Type": "application/json"}
print("[dashboard-setup] Authenticated.")

# ── Enable public sharing ─────────────────────────────────────────────────────
requests.put(f"{BASE}/setting/enable-public-sharing", headers=H,
             json={"value": True}).raise_for_status()
print("[dashboard-setup] Public sharing enabled.")

# ── Wait for Elections DB ─────────────────────────────────────────────────────
DB_ID = None
for attempt in range(30):
    dbs = requests.get(f"{BASE}/database", headers=H).json().get("data", [])
    match = next((d for d in dbs if d["name"] == "Elections"), None)
    if match:
        DB_ID = match["id"]
        print(f"[dashboard-setup] Elections DB found (id={DB_ID}).")
        break
    print(f"[dashboard-setup] Waiting for Elections DB... ({attempt+1}/30)")
    time.sleep(5)

if not DB_ID:
    print("[dashboard-setup] ERROR: Elections DB not found after retries.")
    sys.exit(1)

# ── Idempotency check: skip entirely if both dashboards already exist ──────────
existing_dashboards = requests.get(f"{BASE}/dashboard", headers=H).json()
existing_names = {d["name"] for d in existing_dashboards}
if DASH1_NAME in existing_names and DASH2_NAME in existing_names:
    print("[dashboard-setup] Both dashboards already exist. Nothing to do.")
    sys.exit(0)

# ── Cleanup: delete existing dashboards and their cards ───────────────────────
def delete_dashboard(name):
    existing = requests.get(f"{BASE}/dashboard", headers=H).json()
    for d in existing:
        if d["name"] == name:
            dash_id = d["id"]
            detail = requests.get(f"{BASE}/dashboard/{dash_id}", headers=H).json()
            card_ids = [
                dc["card"]["id"]
                for dc in detail.get("dashcards", [])
                if dc.get("card")
            ]
            requests.delete(f"{BASE}/dashboard/{dash_id}", headers=H)
            for cid in card_ids:
                requests.delete(f"{BASE}/card/{cid}", headers=H)
            print(f"[dashboard-setup] Deleted dashboard '{name}' and {len(card_ids)} cards.")

delete_dashboard(DASH1_NAME)
delete_dashboard(DASH2_NAME)

# ── Helpers ───────────────────────────────────────────────────────────────────
def make_tag(tag_id, required=False):
    return {
        "codepost": {
            "id": tag_id,
            "name": "codepost",
            "display-name": "Code postal",
            "type": "text",
            "required": required,
        }
    }

def create_card(name, sql, tag_id, required=False, display="bar", viz=None):
    r = requests.post(f"{BASE}/card", headers=H, json={
        "name": name,
        "display": display,
        "dataset_query": {
            "type": "native",
            "native": {"query": sql, "template-tags": make_tag(tag_id, required)},
            "database": DB_ID,
        },
        "visualization_settings": viz or {},
    })
    r.raise_for_status()
    cid = r.json()["id"]
    print(f"[dashboard-setup]   Card '{name}' → id={cid}")
    return cid

def dropdown_param(param_id):
    return {
        "id": param_id, "name": "Code postal", "slug": "codepost",
        "type": "string/=", "sectionId": "string",
        "values_source_type": "static-list",
        "values_source_config": {"values": CODEPOST_VALUES},
    }

def required_dropdown_param(param_id):
    return {
        "id": param_id, "name": "Code postal", "slug": "codepost",
        "type": "string/=", "sectionId": "string",
        "required": True,
        "values_source_type": "static-list",
        "values_source_config": {"values": CODEPOST_VALUES},
    }

def mapp(param_id, card_id):
    return {"parameter_id": param_id, "card_id": card_id,
            "target": ["variable", ["template-tag", "codepost"]]}

def make_dashboard(name, params, dashcards):
    r = requests.post(f"{BASE}/dashboard", headers=H,
                      json={"name": name, "parameters": params})
    r.raise_for_status()
    dash_id = r.json()["id"]
    r2 = requests.put(f"{BASE}/dashboard/{dash_id}/cards", headers=H,
                      json={"cards": dashcards})
    r2.raise_for_status()
    pub = requests.post(f"{BASE}/dashboard/{dash_id}/public_link", headers=H).json()
    pub_url = f"{os.getenv('METABASE_URL', 'http://metabase:3000')}/public/dashboard/{pub['uuid']}"
    print(f"[dashboard-setup] Dashboard '{name}' → id={dash_id}")
    print(f"[dashboard-setup]   Public URL: {pub_url}")
    return dash_id

def dc(i, card_id, param_id, col, row, sx, sy):
    """Build a dashcard dict."""
    return {
        "id": -(i+1), "card_id": card_id,
        "col": col, "row": row, "size_x": sx, "size_y": sy,
        "series": [], "visualization_settings": {},
        "parameter_mappings": [mapp(param_id, card_id)],
    }


# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD 1 — Vue globale
# ══════════════════════════════════════════════════════════════════════════════
print("[dashboard-setup] Creating Dashboard 1 (vue globale)...")
t1 = str(uuid.uuid4())
p1 = str(uuid.uuid4())

c1_compare = create_card("Comparaison Tour 1 vs Tour 2", """
SELECT COALESCE(n.libelle, c.nuance) AS "Famille politique",
  sum(CASE WHEN id_election = '2026_muni_t1' THEN voix ELSE 0 END) AS tour1,
  sum(CASE WHEN id_election = '2026_muni_t2' THEN voix ELSE 0 END) AS tour2
FROM candidats_results c
LEFT JOIN bureauvote b ON c.code_bv::integer = b.num
LEFT JOIN nuances n ON c.nuance = n.code
WHERE code_departement = '69' [[AND b.codepost = {{codepost}}]]
GROUP BY "Famille politique"
ORDER BY tour2 DESC
""".strip(), t1, viz={
    "graph.dimensions": ["Famille politique"], "graph.metrics": ["tour1", "tour2"],
    "graph.x_axis.title_text": "Famille politique",
})

c1_nuance = create_card("Voix par nuance", """
SELECT id_election, COALESCE(n.libelle, c.nuance) AS "Famille politique", sum(c.voix) AS voix
FROM candidats_results c
LEFT JOIN bureauvote b ON c.code_bv::integer = b.num
LEFT JOIN nuances n ON c.nuance = n.code
WHERE code_departement = '69' [[AND b.codepost = {{codepost}}]]
GROUP BY id_election, "Famille politique"
ORDER BY id_election, voix DESC
""".strip(), t1, viz={
    "graph.dimensions": ["Famille politique"], "graph.metrics": ["voix"],
    "stackable.stack_type": "stacked",
})

c1_codepost = create_card("Voix par code postal", """
SELECT b.codepost, COALESCE(n.libelle, c.nuance) AS "Famille politique", id_election, sum(c.voix) AS voix
FROM candidats_results c
LEFT JOIN bureauvote b ON c.code_bv::integer = b.num
LEFT JOIN nuances n ON c.nuance = n.code
WHERE code_departement = '69' [[AND b.codepost = {{codepost}}]]
GROUP BY b.codepost, "Famille politique", id_election
ORDER BY b.codepost, voix DESC
""".strip(), t1, viz={
    "graph.dimensions": ["codepost", "Famille politique"], "graph.metrics": ["voix"],
    "stackable.stack_type": "stacked",
})

c1_legend = create_card("Correspondance Nuance → Liste", """
SELECT DISTINCT c.nuance AS "Code", n.libelle AS "Famille politique",
  libelle_abrege_liste AS "Nom liste (abrégé)", libelle_etendu_liste AS "Nom liste (complet)"
FROM candidats_results c
LEFT JOIN bureauvote b ON c.code_bv::integer = b.num
LEFT JOIN nuances n ON c.nuance = n.code
WHERE code_departement = '69' [[AND b.codepost = {{codepost}}]]
ORDER BY c.nuance
""".strip(), t1, display="table")

make_dashboard(DASH1_NAME, [dropdown_param(p1)], [
    dc(0, c1_compare,  p1,  0,  0, 24,  7),
    dc(1, c1_nuance,   p1,  0,  7, 12,  8),
    dc(2, c1_codepost, p1, 12,  7, 12,  8),
    dc(3, c1_legend,   p1,  0, 15, 24,  6),
])


# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD 2 — Détail par bureau
# ══════════════════════════════════════════════════════════════════════════════
print("[dashboard-setup] Creating Dashboard 2 (détail par bureau)...")
t2 = str(uuid.uuid4())
p2 = str(uuid.uuid4())

c2_t1 = create_card("Tour 1 — Voix par bureau et nuance", """
SELECT b.nom AS "Bureau", COALESCE(n.libelle, c.nuance) AS "Famille politique",
  sum(c.voix) AS voix
FROM candidats_results c
LEFT JOIN bureauvote b ON c.code_bv::integer = b.num
LEFT JOIN nuances n ON c.nuance = n.code
WHERE code_departement = '69' AND id_election = '2026_muni_t1' AND b.codepost = {{codepost}}
GROUP BY b.nom, "Famille politique"
ORDER BY b.nom, voix DESC
""".strip(), t2, required=True, viz={
    "graph.dimensions": ["Bureau", "Famille politique"], "graph.metrics": ["voix"],
    "stackable.stack_type": "stacked",
    "graph.x_axis.title_text": "Bureau",
})

c2_t2 = create_card("Tour 2 — Voix par bureau et nuance", """
SELECT b.nom AS "Bureau", COALESCE(n.libelle, c.nuance) AS "Famille politique",
  sum(c.voix) AS voix
FROM candidats_results c
LEFT JOIN bureauvote b ON c.code_bv::integer = b.num
LEFT JOIN nuances n ON c.nuance = n.code
WHERE code_departement = '69' AND id_election = '2026_muni_t2' AND b.codepost = {{codepost}}
GROUP BY b.nom, "Famille politique"
ORDER BY b.nom, voix DESC
""".strip(), t2, required=True, viz={
    "graph.dimensions": ["Bureau", "Famille politique"], "graph.metrics": ["voix"],
    "stackable.stack_type": "stacked",
    "graph.x_axis.title_text": "Bureau",
})

c2_legend = create_card("Correspondance Nuance → Liste", """
SELECT DISTINCT c.nuance AS "Code", n.libelle AS "Famille politique",
  libelle_abrege_liste AS "Nom liste (abrégé)", libelle_etendu_liste AS "Nom liste (complet)"
FROM candidats_results c
LEFT JOIN bureauvote b ON c.code_bv::integer = b.num
LEFT JOIN nuances n ON c.nuance = n.code
WHERE code_departement = '69' AND b.codepost = {{codepost}}
ORDER BY c.nuance
""".strip(), t2, required=True, display="table")

c2_ref = create_card("Référence bureaux", """
SELECT b.adresse AS "Adresse", b.nom AS "Bureau", b.commune AS "Commune"
FROM bureauvote b
WHERE b.codepost = {{codepost}}
ORDER BY b.nom
""".strip(), t2, required=True, display="table")

MAP_SQL = """
WITH votes AS (
  SELECT b.num, b.nom,
    SPLIT_PART(REPLACE(REPLACE(b.the_geom, 'POINT (', ''), ')', ''), ' ', 1)::float AS longitude,
    SPLIT_PART(REPLACE(REPLACE(b.the_geom, 'POINT (', ''), ')', ''), ' ', 2)::float AS latitude,
    c.nuance, sum(c.voix) AS voix,
    sum(sum(c.voix)) OVER (PARTITION BY b.num) AS total_voix
  FROM candidats_results c
  LEFT JOIN bureauvote b ON c.code_bv::integer = b.num
  WHERE code_departement = '69' AND b.codepost = {{codepost}}
    AND id_election = '{tour}'
  GROUP BY b.num, b.the_geom, b.nom, c.nuance
), pivot AS (
  SELECT num AS "Bureau N°", MAX(nom) AS "Bureau", latitude, longitude,
    MAX(total_voix)                                                                  AS "Total voix",
    ROUND(SUM(voix) FILTER (WHERE nuance='LUG')  * 100.0 / MAX(total_voix), 1)     AS "Union de la gauche %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LDVG') * 100.0 / MAX(total_voix), 1)     AS "Divers gauche %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LFI')  * 100.0 / MAX(total_voix), 1)     AS "La France insoumise %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LDVC') * 100.0 / MAX(total_voix), 1)     AS "Divers centre %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LDVD') * 100.0 / MAX(total_voix), 1)     AS "Divers droite %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LRN')  * 100.0 / MAX(total_voix), 1)     AS "Rassemblement National %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LUDR') * 100.0 / MAX(total_voix), 1)     AS "Union de la droite %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LUXD') * 100.0 / MAX(total_voix), 1)     AS "Divers droite (autre) %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LEXD') * 100.0 / MAX(total_voix), 1)     AS "Extrême droite %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LEXG') * 100.0 / MAX(total_voix), 1)     AS "Extrême gauche %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LSOC') * 100.0 / MAX(total_voix), 1)     AS "Parti socialiste %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LVEC') * 100.0 / MAX(total_voix), 1)     AS "Europe Ecologie-Les Verts %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LCOM') * 100.0 / MAX(total_voix), 1)     AS "Parti communiste %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LREM') * 100.0 / MAX(total_voix), 1)     AS "La République en marche %",
    ROUND(SUM(voix) FILTER (WHERE nuance='LLR')  * 100.0 / MAX(total_voix), 1)     AS "Les Républicains %",
    ROUND(SUM(voix) FILTER (WHERE nuance='ABST') * 100.0 / MAX(total_voix), 1)     AS "Abstentions %",
    ROUND(SUM(voix) FILTER (WHERE nuance='BLANC')* 100.0 / MAX(total_voix), 1)     AS "Bulletins blancs %",
    ROUND(SUM(voix) FILTER (WHERE nuance='NUL')  * 100.0 / MAX(total_voix), 1)     AS "Bulletins nuls %"
  FROM votes
  GROUP BY num, latitude, longitude
)
SELECT * FROM pivot ORDER BY "Bureau N°"
"""

MAP_VIZ = {
    "map.type": "pin",
    "map.latitude_column": "latitude",
    "map.longitude_column": "longitude",
    "map.metric_column": "Total voix",
}

c2_map_t1 = create_card("Tour 1 — Carte des bureaux (nuance dominante)",
    MAP_SQL.strip().replace('{tour}', '2026_muni_t1'),
    t2, required=True, display="map", viz=MAP_VIZ)

c2_map_t2 = create_card("Tour 2 — Carte des bureaux (nuance dominante)",
    MAP_SQL.strip().replace('{tour}', '2026_muni_t2'),
    t2, required=True, display="map", viz=MAP_VIZ)

make_dashboard(DASH2_NAME, [required_dropdown_param(p2)], [
    dc(0, c2_map_t1, p2,  0,  0, 12, 14),
    dc(1, c2_map_t2, p2, 12,  0, 12, 14),
    dc(2, c2_t1,    p2,  0, 14, 24, 10),
    dc(3, c2_t2,    p2,  0, 24, 24, 10),
    dc(4, c2_legend,p2,  0, 34, 12,  8),
    dc(5, c2_ref,   p2, 12, 34, 12,  8),
])

print("[dashboard-setup] ✅ Done.")
