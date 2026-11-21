CREATE TABLE IF NOT EXISTS task_batches (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_id VARCHAR(36) REFERENCES sources(id) ON DELETE SET NULL,
    source_title TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('single_range', 'split_full_source')),
    source_duration_seconds INTEGER NOT NULL CHECK (source_duration_seconds > 0),
    source_limit_seconds INTEGER NOT NULL CHECK (source_limit_seconds >= source_duration_seconds),
    selection JSONB NOT NULL,
    total_parts INTEGER NOT NULL CHECK (total_parts > 0),
    original_reference TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS task_batches_user_created_idx ON task_batches(user_id, created_at DESC);

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS batch_id VARCHAR(36) REFERENCES task_batches(id) ON DELETE CASCADE;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS part_index INTEGER;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS part_start_seconds INTEGER;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS part_end_seconds INTEGER;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS part_dispatched_at TIMESTAMPTZ;

ALTER TABLE tasks ADD CONSTRAINT tasks_source_part_valid CHECK (
    (batch_id IS NULL AND part_index IS NULL AND part_start_seconds IS NULL AND part_end_seconds IS NULL)
    OR (batch_id IS NOT NULL AND part_index IS NOT NULL AND part_index >= 0
        AND part_start_seconds IS NOT NULL AND part_start_seconds >= 0
        AND part_end_seconds IS NOT NULL AND part_end_seconds > part_start_seconds
        AND source_duration_seconds IS NOT NULL AND source_duration_seconds = part_end_seconds - part_start_seconds)
);

CREATE UNIQUE INDEX IF NOT EXISTS tasks_batch_part_idx ON tasks(batch_id, part_index) WHERE batch_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS tasks_batch_outbox_idx ON tasks(created_at, part_index)
    WHERE batch_id IS NOT NULL AND part_dispatched_at IS NULL AND status = 'queued';
