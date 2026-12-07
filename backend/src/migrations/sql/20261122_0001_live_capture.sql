-- Live capture admission stays off until route and operating gates pass.
CREATE TABLE IF NOT EXISTS live_sessions (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    team_id VARCHAR(36) REFERENCES teams(id) ON DELETE RESTRICT,
    platform TEXT NOT NULL CHECK (platform IN ('youtube', 'twitch')),
    source_url TEXT NOT NULL,
    broadcast_id TEXT NOT NULL,
    settings_version INTEGER NOT NULL CHECK (settings_version > 0),
    settings JSONB NOT NULL,
    capture_state TEXT NOT NULL DEFAULT 'queued' CHECK (capture_state IN ('queued','connecting','capturing','reconnecting','stopping','stopped','failed')),
    stop_reason TEXT,
    hard_deadline TIMESTAMPTZ NOT NULL,
    stop_requested_at TIMESTAMPTZ,
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    lease_owner TEXT,
    lease_epoch BIGINT NOT NULL DEFAULT 0 CHECK (lease_epoch >= 0),
    lease_expires_at TIMESTAMPTZ,
    heartbeat_at TIMESTAMPTZ,
    cursor JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS live_sessions_lease_idx ON live_sessions(lease_expires_at) WHERE capture_state IN ('queued','connecting','capturing','reconnecting','stopping');
CREATE INDEX IF NOT EXISTS live_sessions_user_created_idx ON live_sessions(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS live_sessions_team_created_idx ON live_sessions(team_id, created_at DESC) WHERE team_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS live_windows (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL REFERENCES live_sessions(id) ON DELETE RESTRICT,
    window_index INTEGER NOT NULL CHECK (window_index >= 0),
    state TEXT NOT NULL DEFAULT 'reserved' CHECK (state IN ('reserved','sealing','ready','accepted','discarded','failed')),
    source_start_seconds DOUBLE PRECISION,
    source_end_seconds DOUBLE PRECISION,
    measured_duration_seconds DOUBLE PRECISION CHECK (measured_duration_seconds IS NULL OR measured_duration_seconds > 0),
    media_object_key TEXT,
    media_sha256 VARCHAR(64),
    media_bytes BIGINT CHECK (media_bytes IS NULL OR media_bytes > 0),
    validation JSONB NOT NULL DEFAULT '{}'::jsonb,
    task_id VARCHAR(36) UNIQUE REFERENCES tasks(id) ON DELETE SET NULL,
    gap JSONB,
    failure_code TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(session_id, window_index),
    CHECK ((source_start_seconds IS NULL AND source_end_seconds IS NULL) OR (source_start_seconds >= 0 AND source_end_seconds > source_start_seconds))
);
CREATE INDEX IF NOT EXISTS live_windows_state_idx ON live_windows(state, updated_at);
CREATE INDEX IF NOT EXISTS live_windows_session_order_idx ON live_windows(session_id, window_index);

CREATE TABLE IF NOT EXISTS live_spend_reservations (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL REFERENCES live_sessions(id) ON DELETE RESTRICT,
    window_id VARCHAR(36) REFERENCES live_windows(id) ON DELETE RESTRICT,
    operation_key TEXT NOT NULL,
    provider TEXT NOT NULL,
    reserved_microusd BIGINT NOT NULL CHECK (reserved_microusd > 0),
    actual_microusd BIGINT CHECK (actual_microusd IS NULL OR actual_microusd >= 0),
    state TEXT NOT NULL DEFAULT 'reserved' CHECK (state IN ('reserved','reconciled','spent','released','uncertain')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    reconciled_at TIMESTAMPTZ,
    UNIQUE(session_id, operation_key)
);
CREATE INDEX IF NOT EXISTS live_spend_session_state_idx ON live_spend_reservations(session_id, state);

INSERT INTO feature_flags(key, description, web_enabled, ios_enabled, admins_bypass)
VALUES ('live_youtube_capture', 'Live YouTube capture admission', false, false, false),
       ('live_twitch_capture', 'Live Twitch capture admission', false, false, false)
ON CONFLICT (key) DO NOTHING;
