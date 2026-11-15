-- Campaigns: reusable caption/description/hashtag/mention rule sets that a
-- task follows when generating per-platform post content.
CREATE TABLE IF NOT EXISTS campaigns (
    id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    description TEXT,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    -- Documented keys: caption_structure, title_rules, credits_line,
    -- mention_policy, tone, hashtag_rules ({required, optional, max_count}).
    rules JSONB NOT NULL DEFAULT '{}'::jsonb,
    -- Per-platform rule overrides keyed by provider (youtube, instagram, ...).
    platform_overrides JSONB NOT NULL DEFAULT '{}'::jsonb,
    -- Platforms this campaign targets (empty means every connected platform).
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
    -- generated_clips is created by the backend, so the clip foreign key is
    -- added by the backend migration (Prisma may run before it exists).
    clip_id VARCHAR(36),
    campaign_id VARCHAR(36) REFERENCES campaigns(id) ON DELETE SET NULL,
    provider VARCHAR(20) NOT NULL,
    title VARCHAR(255),
    caption TEXT,
    hashtags TEXT[] NOT NULL DEFAULT '{}',
    -- Resolved mentions, e.g. {"creator": {"youtube": "roshan@89", "instagram": "roshan_89"}}.
    mentions JSONB NOT NULL DEFAULT '{}'::jsonb,
    -- Placeholder tokens the generator could not resolve, e.g. ["{{mention.instagram}}"].
    unresolved JSONB NOT NULL DEFAULT '[]'::jsonb,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    -- Set when the campaign rules changed after this content was generated.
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

-- Campaign attached to a task (SET NULL so deleting a campaign keeps tasks).
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS campaign_id VARCHAR(36);

-- Re-runnable: whichever runner goes first ends up with the constraint.
ALTER TABLE tasks DROP CONSTRAINT IF EXISTS tasks_campaign_id_fkey;

ALTER TABLE tasks
ADD CONSTRAINT tasks_campaign_id_fkey
FOREIGN KEY (campaign_id) REFERENCES campaigns(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_tasks_campaign_id ON tasks(campaign_id);

-- Posts remember the campaign whose rules shaped their copy.
ALTER TABLE social_posts ADD COLUMN IF NOT EXISTS campaign_id VARCHAR(36);

ALTER TABLE social_posts DROP CONSTRAINT IF EXISTS social_posts_campaign_id_fkey;

ALTER TABLE social_posts
ADD CONSTRAINT social_posts_campaign_id_fkey
FOREIGN KEY (campaign_id) REFERENCES campaigns(id) ON DELETE SET NULL;

-- Re-runnable: Prisma may create clip_social_content before the backend
-- migration that owns generated_clips.
ALTER TABLE clip_social_content DROP CONSTRAINT IF EXISTS clip_social_content_clip_id_fkey;

ALTER TABLE clip_social_content
ADD CONSTRAINT clip_social_content_clip_id_fkey
FOREIGN KEY (clip_id) REFERENCES generated_clips(id) ON DELETE CASCADE;
