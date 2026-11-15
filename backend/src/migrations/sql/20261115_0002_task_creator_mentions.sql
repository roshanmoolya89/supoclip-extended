-- Creators featured in a task, with the per-platform handles found in its
-- transcript. Written once per task by the creator mention service, before
-- the per-clip post content is generated. Shape:
-- {"creators": [{"name", "role", "handles": {"youtube", "instagram", "tiktok"}, "evidence"}],
--  "extracted_at", "transcript_source"}
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS creator_mentions JSONB NOT NULL DEFAULT '{}'::jsonb;

-- NULL until extraction is requested, then pending, completed, failed or skipped.
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS creator_mentions_status VARCHAR(20);
