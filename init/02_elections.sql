\connect elections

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

COPY candidats_results
FROM '/generated/candidats_results.csv'
DELIMITER ';'
CSV HEADER;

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

COPY bureauvote
FROM '/data/bureauvote.csv'
DELIMITER ','
CSV HEADER;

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
