-- ABSA narrative summaries: one per source, written by the LLM summarizer.

CREATE TABLE IF NOT EXISTS absa_summaries (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id   UUID NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    summary     TEXT NOT NULL,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    llm_model   TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_absa_summaries_source_id
    ON absa_summaries(source_id);
