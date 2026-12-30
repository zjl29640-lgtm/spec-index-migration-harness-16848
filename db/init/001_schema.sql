CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'uncategorised',
    locale TEXT NOT NULL DEFAULT 'und',
    popularity DOUBLE PRECISION NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT 'epoch',
    shard INTEGER NOT NULL DEFAULT 0,
    term_weights JSONB NOT NULL DEFAULT '{}'::jsonb,
    field_tokens JSONB NOT NULL DEFAULT '{}'::jsonb,
    stored_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS documents_category_idx ON documents (category);
CREATE INDEX IF NOT EXISTS documents_locale_idx ON documents (locale);
CREATE INDEX IF NOT EXISTS documents_shard_idx ON documents (shard);
CREATE INDEX IF NOT EXISTS documents_term_weights_idx
    ON documents USING GIN (term_weights);

CREATE TABLE IF NOT EXISTS index_runs (
    id BIGSERIAL PRIMARY KEY,
    checksum TEXT NOT NULL,
    input_count INTEGER NOT NULL,
    indexed_count INTEGER NOT NULL,
    dropped JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS index_runs_checksum_idx ON index_runs (checksum);
