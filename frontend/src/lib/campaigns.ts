import type { SocialProviderId } from "@/lib/social";

// Campaign rule sets: the template (caption structure, hashtags, credits,
// mention policy) applied when generating per-clip, per-platform post content.
// Actual content lives on the clip (clip_social_content), never in a campaign.

export type CampaignHashtagRules = {
  required?: string[];
  optional?: string[];
  max_count?: number;
};

export type CampaignRules = {
  caption_structure?: string;
  title_rules?: string;
  credits_line?: string;
  mention_policy?: string;
  tone?: string;
  topics_to_avoid?: string;
  hashtag_rules?: CampaignHashtagRules;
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

export const CAMPAIGN_PLATFORMS = ["youtube", "instagram", "tiktok"] as const;

export type ClipSocialContent = {
  id: string;
  user_id: string;
  task_id: string;
  clip_id: string;
  campaign_id?: string | null;
  provider: SocialProviderId;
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

export const PLACEHOLDER_RE = /\{\{\s*mention\.([a-z]+)\s*\}\}/g;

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
