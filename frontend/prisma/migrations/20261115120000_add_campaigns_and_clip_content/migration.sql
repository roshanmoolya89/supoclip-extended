-- Mirrors backend/src/migrations/sql/20261115_0001_campaign_content.sql.
-- The campaigns/clip_social_content FKs to generated_clips and the
-- tasks/social_posts constraints are owned by the backend migration, which
-- adds them re-runnably whichever runner goes first.

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Campaigns: reusable caption/description/hashtag/mention rule sets that a
-- task follows when generating per-platform post content.
CREATE TABLE IF NOT EXISTS campaigns (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    description TEXT,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    rules JSONB NOT NULL DEFAULT '{}'::jsonb,
    platform_overrides JSONB NOT NULL DEFAULT '{}'::jsonb,
    platforms TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_campaigns_user_id ON campaigns(user_id);

-- At most one default campaign per user.
CREATE UNIQUE INDEX IF NOT EXISTS idx_campaigns_single_default
ON campaigns(user_id) WHERE is_default;

-- Generated per-platform post content for a clip (title, caption, hashtags,
-- resolved mentions). One row per clip per platform provider.
CREATE TABLE IF NOT EXISTS clip_social_content (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    task_id VARCHAR(36) REFERENCES tasks(id) ON DELETE CASCADE,
    clip_id VARCHAR(36),
    campaign_id VARCHAR(36) REFERENCES campaigns(id) ON DELETE SET NULL,
    provider VARCHAR(20) NOT NULL,
    title VARCHAR(255),
    caption TEXT,
    hashtags TEXT[] NOT NULL DEFAULT '{}',
    mentions JSONB NOT NULL DEFAULT '{}'::jsonb,
    unresolved JSONB NOT NULL DEFAULT '[]'::jsonb,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    stale BOOLEAN NOT NULL DEFAULT FALSE,
    generated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_clip_social_content_user_id ON clip_social_content(user_id);

CREATE INDEX IF NOT EXISTS idx_clip_social_content_task_id ON clip_social_content(task_id);

CREATE INDEX IF NOT EXISTS idx_clip_social_content_clip_id ON clip_social_content(clip_id);

CREATE UNIQUE INDEX IF NOT EXISTS idx_clip_social_content_clip_provider
ON clip_social_content(clip_id, provider);

-- Shared-table columns (idempotent so either runner can go first).
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS campaign_id VARCHAR(36);

ALTER TABLE social_posts ADD COLUMN IF NOT EXISTS campaign_id VARCHAR(36);
