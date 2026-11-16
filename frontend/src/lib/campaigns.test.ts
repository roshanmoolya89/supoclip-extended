import { describe, expect, it } from "vitest";
import {
  CAMPAIGN_PLATFORMS,
  findPlaceholders,
  getCampaignPlatformLabel,
  isValidCampaignPlatformSlug,
  normalizeCampaignPlatform,
} from "./campaigns";

describe("campaign placeholder utility", () => {
  it("matches double-brace mention placeholders including expanded platforms", () => {
    const text = "Check out this clip by {{mention.instagram}}, {{ mention.x }} and {{ mention.linkedin }}!";
    expect(findPlaceholders(text)).toEqual(["{{mention.instagram}}", "{{mention.x}}", "{{mention.linkedin}}"]);
  });

  it("handles whitespace variations inside placeholders", () => {
    const text = "Follow {{   mention.tiktok   }} now";
    expect(findPlaceholders(text)).toEqual(["{{mention.tiktok}}"]);
  });

  it("returns empty array when no placeholders are present", () => {
    const text = "Follow @creator and @guest on YouTube and TikTok!";
    expect(findPlaceholders(text)).toEqual([]);
  });

  it("deduplicates identical placeholders", () => {
    const text = "{{mention.instagram}} and again {{mention.instagram}}";
    expect(findPlaceholders(text)).toEqual(["{{mention.instagram}}"]);
  });

  it("handles null and empty input gracefully", () => {
    expect(findPlaceholders("")).toEqual([]);
    expect(findPlaceholders(null as unknown as string)).toEqual([]);
  });

  it("supports video_rules and subtitle_rules in campaign rules", () => {
    const rules = {
      video_rules: {
        output_format: "vertical_fit" as const,
        clip_length: "campaign",
        instructions: "Clip funny moments",
        creator_overlay: "misfitz",
      },
      subtitle_rules: {
        caption_template: "misfitz_campaign",
        font_family: "Montserrat",
        font_size: 24,
        font_color: "#FFDD00",
      },
    };
    expect(rules.video_rules.output_format).toBe("vertical_fit");
    expect(rules.video_rules.instructions).toBe("Clip funny moments");
    expect(rules.subtitle_rules.caption_template).toBe("misfitz_campaign");
  });

  it("validates and normalizes expanded and custom campaign platforms", () => {
    expect(CAMPAIGN_PLATFORMS).toContain("x");
    expect(CAMPAIGN_PLATFORMS).toContain("linkedin");
    expect(CAMPAIGN_PLATFORMS).toContain("threads");
    expect(CAMPAIGN_PLATFORMS).toContain("facebook");

    expect(normalizeCampaignPlatform("TWITTER")).toBe("x");
    expect(normalizeCampaignPlatform("  X  ")).toBe("x");
    expect(normalizeCampaignPlatform("LinkedIn")).toBe("linkedin");

    expect(isValidCampaignPlatformSlug("x")).toBe(true);
    expect(isValidCampaignPlatformSlug("linkedin")).toBe(true);
    expect(isValidCampaignPlatformSlug("custom-blog")).toBe(true);
    expect(isValidCampaignPlatformSlug("invalid slug with spaces")).toBe(false);
    expect(isValidCampaignPlatformSlug("too_long_slug_longer_than_twenty_characters")).toBe(false);

    expect(getCampaignPlatformLabel("x")).toBe("X (Twitter)");
    expect(getCampaignPlatformLabel("linkedin")).toBe("LinkedIn");
    expect(getCampaignPlatformLabel("my_custom_platform")).toBe("my_custom_platform");
  });
});
