import type { SocialProviderId } from "@/lib/social";

// Campaign rule sets: the template (caption structure, hashtags, credits,
// mention policy) applied when generating per-clip, per-platform post content.
// Actual content lives on the clip (clip_social_content), never in a campaign.

export type CampaignHashtagRules = {
  required?: string[];
  optional?: string[];
  max_count?: number;
};

export type CampaignVideoRules = {
  output_format?: "vertical" | "vertical_fit" | "vertical_pan" | "vertical_split" | "original";
  clip_length?: string;
  instructions?: string;
  creator_overlay?: string;
};

export type CampaignSubtitleRules = {
  caption_template?: string;
  font_family?: string | null;
  font_size?: number | null;
  font_color?: string | null;
};

export type CampaignRules = {
  caption_structure?: string;
  title_rules?: string;
  credits_line?: string;
  mention_policy?: string;
  tone?: string;
  topics_to_avoid?: string;
  hashtag_rules?: CampaignHashtagRules;
  video_rules?: CampaignVideoRules;
  subtitle_rules?: CampaignSubtitleRules;
};

export type CampaignPlatformOverride = {
  caption_structure?: string;
  title_rules?: string;
  hashtags?: string[];
  credits_line?: string;
  mention_policy?: string;
};

export type Campaign = {
  id: string;
  name: string;
  description?: string | null;
  is_default: boolean;
  rules: CampaignRules;
  platform_overrides: Record<string, CampaignPlatformOverride>;
  platforms: string[];
  created_at?: string | null;
  updated_at?: string | null;
};

export type CampaignPayload = {
  name: string;
  description?: string | null;
  is_default?: boolean;
  rules?: CampaignRules;
  platform_overrides?: Record<string, CampaignPlatformOverride>;
  platforms?: string[];
};

export const BUILTIN_CAMPAIGN_PLATFORMS = [
  "youtube",
  "instagram",
  "tiktok",
  "x",
  "linkedin",
  "threads",
  "facebook",
] as const;

export type BuiltinCampaignPlatform = (typeof BUILTIN_CAMPAIGN_PLATFORMS)[number];

export const CAMPAIGN_PLATFORMS = BUILTIN_CAMPAIGN_PLATFORMS;

export const CAMPAIGN_PLATFORM_LABELS: Record<string, string> = {
  youtube: "YouTube Shorts",
  instagram: "Instagram Reels",
  tiktok: "TikTok",
  x: "X (Twitter)",
  twitter: "X (Twitter)",
  linkedin: "LinkedIn",
  threads: "Threads",
  facebook: "Facebook",
};

export function normalizeCampaignPlatform(platform: string): string {
  const norm = (platform || "").trim().toLowerCase();
  if (norm === "twitter") return "x";
  return norm;
}

export function isValidCampaignPlatformSlug(platform: string): boolean {
  const norm = normalizeCampaignPlatform(platform);
  return /^[a-z0-9_-]{1,20}$/.test(norm);
}

export function getCampaignPlatformLabel(platform: string): string {
  const norm = normalizeCampaignPlatform(platform);
  return CAMPAIGN_PLATFORM_LABELS[norm] || platform;
}

export type ClipSocialContent = {
  id: string;
  user_id: string;
  task_id: string;
  clip_id: string;
  campaign_id?: string | null;
  provider: SocialProviderId | string;
  title?: string | null;
  caption?: string | null;
  hashtags: string[];
  mentions: Record<string, string | null>;
  unresolved: string[];
  warnings: Array<{ code: string; [key: string]: unknown }>;
  stale: boolean;
  generated_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
};

// The API returns newest first. Keep platform-specific titles on their own platform.
export function publishingCopy(content: ClipSocialContent[], clipId: string, provider: string) {
  const versions = content.filter((item) => item.clip_id === clipId);
  const exact = versions.find((item) => item.provider === provider);
  if (exact) return exact;
  const fallback = versions.find((item) => !item.stale && item.caption?.trim())
    ?? versions.find((item) => item.caption?.trim());
  return fallback ? { ...fallback, title: null } : undefined;
}

export const PLACEHOLDER_RE = /\{\{\s*mention\.([a-z0-9_-]+)\s*\}\}/g;

export function findPlaceholders(text: string): string[] {
  const matches = (text || "").match(PLACEHOLDER_RE);
  if (!matches) return [];
  return Array.from(new Set(matches.map((m) => m.replace(/\s+/g, ""))));
}

export function parseHashtagInput(input: string): string[] {
  // Accept "#tag, #other tag2" style input; store normalized tags without '#'.
  const seen = new Set<string>();
  const tags: string[] = [];
  for (const part of input.split(/[\s,]+/)) {
    const tag = part.trim().replace(/^#+/, "").trim();
    if (!tag) continue;
    const key = tag.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    tags.push(tag);
  }
  return tags;
}

export function formatHashtagList(tags: string[] | undefined): string {
  return (tags ?? []).map((tag) => `#${tag}`).join(" ");
}
