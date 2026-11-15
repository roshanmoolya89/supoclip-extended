import { describe, expect, it } from "vitest";
import { findPlaceholders } from "./campaigns";

describe("campaign placeholder utility", () => {
  it("matches double-brace mention placeholders", () => {
    const text = "Check out this clip by {{mention.instagram}} and {{ mention.youtube }}!";
    expect(findPlaceholders(text)).toEqual(["{{mention.instagram}}", "{{mention.youtube}}"]);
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
});
