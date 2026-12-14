CREATE EXTENSION IF NOT EXISTS unaccent;

-- A dedicated configuration so that "prejudice" matches "préjudice". Naming it in
-- to_tsvector keeps the expression immutable, which a generated column requires.
CREATE TEXT SEARCH CONFIGURATION french_unaccent (COPY = french);
ALTER TEXT SEARCH CONFIGURATION french_unaccent
    ALTER MAPPING FOR hword, hword_part, word WITH unaccent, french_stem;

CREATE TABLE chunk (
    id           text PRIMARY KEY,
    article_id   text NOT NULL REFERENCES article_version (id) ON DELETE CASCADE,
    position     int NOT NULL,
    num          text NOT NULL,
    content      text NOT NULL,
    source_hash  text NOT NULL,
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector('french_unaccent', content)) STORED,
    UNIQUE (article_id, position)
);

CREATE INDEX chunk_tsv_idx ON chunk USING gin (tsv);
CREATE INDEX chunk_num_idx ON chunk (num);
