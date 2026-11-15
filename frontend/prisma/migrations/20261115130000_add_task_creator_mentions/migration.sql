-- Mirrors backend/src/migrations/sql/20261115_0002_task_creator_mentions.sql.

-- Creators featured in a task, with the per-platform handles found in its transcript.
ALTER TABLE "tasks" ADD COLUMN IF NOT EXISTS "creator_mentions" JSONB NOT NULL DEFAULT '{}'::jsonb;

-- NULL until extraction is requested, then pending, completed, failed or skipped.
ALTER TABLE "tasks" ADD COLUMN IF NOT EXISTS "creator_mentions_status" VARCHAR(20);
