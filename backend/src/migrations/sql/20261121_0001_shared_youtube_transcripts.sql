ALTER TABLE task_batches ADD COLUMN IF NOT EXISTS highlight_plan JSONB;

CREATE TABLE IF NOT EXISTS batch_transcript_windows (
    batch_id VARCHAR(36) NOT NULL REFERENCES task_batches(id) ON DELETE CASCADE,
    start_seconds INTEGER NOT NULL CHECK (start_seconds >= 0),
    end_seconds INTEGER NOT NULL CHECK (end_seconds > start_seconds),
    input_key TEXT NOT NULL,
    payload JSONB NOT NULL,
    PRIMARY KEY (batch_id, start_seconds)
);
