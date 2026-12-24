-- Simplified OpenAlex paper schema for a tracking dashboard.
-- Nested work objects are flattened into one row per paper.

CREATE TABLE IF NOT EXISTS papers (
    openalex_id                 TEXT PRIMARY KEY,          -- W4404402191
    doi                         TEXT,
    title                       TEXT NOT NULL,
    publication_date            DATE,
    publication_year            SMALLINT,

    -- categorical
    work_type                   TEXT,                      -- article, preprint, dataset, ...
    language                    TEXT,
    source_name                 TEXT,                      -- venue / repository
    source_type                 TEXT,                      -- journal, repository, conference, ...
    oa_status                   TEXT,                      -- gold, green, hybrid, closed, ...
    is_oa                       BOOLEAN,
    has_fulltext                BOOLEAN,
    is_retracted                BOOLEAN,
    primary_topic               TEXT,
    primary_subfield            TEXT,
    primary_field               TEXT,
    primary_domain              TEXT,
    first_author                TEXT,
    lead_country                TEXT,                      -- first author's first country code

    -- quantitative
    cited_by_count              INTEGER NOT NULL DEFAULT 0,
    fwci                        DOUBLE PRECISION,          -- field-weighted citation impact
    citation_percentile         DOUBLE PRECISION,          -- 0-1, from citation_normalized_percentile.value
    is_top_1_percent            BOOLEAN,
    is_top_10_percent           BOOLEAN,
    referenced_works_count      INTEGER,
    author_count                INTEGER,
    institutions_distinct_count INTEGER,
    countries_distinct_count    INTEGER,
    locations_count             INTEGER,
    primary_topic_score         DOUBLE PRECISION,

    landing_page_url            TEXT,
    oa_url                      TEXT,
    source_updated_at           TIMESTAMPTZ,
    ingested_at                 TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS papers_publication_date_idx ON papers (publication_date);
CREATE INDEX IF NOT EXISTS papers_work_type_idx ON papers (work_type);
CREATE INDEX IF NOT EXISTS papers_primary_field_idx ON papers (primary_field);
CREATE INDEX IF NOT EXISTS papers_oa_status_idx ON papers (oa_status);
CREATE INDEX IF NOT EXISTS papers_cited_by_count_idx ON papers (cited_by_count DESC);
