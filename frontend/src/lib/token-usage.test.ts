import { describe, expect, it } from "vitest";
import {
  extractTokenUsage,
  formatTokenCount,
  formatTokenNumber,
} from "./token-usage";
import type { WorkflowPlan } from "./workflows";

describe("formatTokenCount", () => {
  it("formats 0 and negative values safely", () => {
    expect(formatTokenCount(0)).toBe("0");
    expect(formatTokenCount(-10)).toBe("0");
    expect(formatTokenCount(Number.NaN)).toBe("0");
  });

  it("formats small numbers directly", () => {
    expect(formatTokenCount(42)).toBe("42");
    expect(formatTokenCount(999)).toBe("999");
  });

  it("formats thousands with k suffix", () => {
    expect(formatTokenCount(1000)).toBe("1k");
    expect(formatTokenCount(1420)).toBe("1.4k");
    expect(formatTokenCount(24000)).toBe("24k");
    expect(formatTokenCount(120400)).toBe("120k");
  });

  it("formats millions with M suffix", () => {
    expect(formatTokenCount(1000000)).toBe("1M");
    expect(formatTokenCount(1550000)).toBe("1.6M");
  });
});

describe("formatTokenNumber", () => {
  it("formats numbers with locale thousands separator", () => {
    expect(formatTokenNumber(1450, "en")).toBe("1,450");
    expect(formatTokenNumber(250000, "en")).toBe("250,000");
  });
});

describe("extractTokenUsage", () => {
  it("returns null for null, undefined or empty plans", () => {
    expect(extractTokenUsage(null)).toBeNull();
    expect(extractTokenUsage(undefined)).toBeNull();
    expect(extractTokenUsage({ version: "v1", workflow: "highlights" })).toBeNull();
  });

  it("returns null if stats exist but total tokens and calls are 0", () => {
    const plan: WorkflowPlan = {
      version: "v1",
      workflow: "highlights",
      stats: { llm_calls: 0, stages: {} },
    };
    expect(extractTokenUsage(plan)).toBeNull();
  });

  it("aggregates tokens, calls, and stages correctly", () => {
    const plan: WorkflowPlan = {
      version: "v1",
      workflow: "series",
      stats: {
        llm_calls: 3,
        stages: {
          outline: {
            calls: 1,
            input_tokens: 1200,
            output_tokens: 300,
            seconds: 1.5,
          },
          series_draft: {
            calls: 1,
            input_tokens: 3500,
            output_tokens: 1500,
            seconds: 4.2,
          },
          social_captions: {
            calls: 1,
            input_tokens: 800,
            output_tokens: 250,
            seconds: 0.9,
          },
        },
      },
    };

    const usage = extractTokenUsage(plan);
    expect(usage).not.toBeNull();
    expect(usage?.totalTokens).toBe(7550);
    expect(usage?.inputTokens).toBe(5500);
    expect(usage?.outputTokens).toBe(2050);
    expect(usage?.llmCalls).toBe(3);

    // Stages sorted descending by totalTokens
    expect(usage?.stages[0].stageKey).toBe("series_draft");
    expect(usage?.stages[0].totalTokens).toBe(5000);
    expect(usage?.stages[0].name).toBe("Series Arc Drafting");

    expect(usage?.stages[1].stageKey).toBe("outline");
    expect(usage?.stages[1].totalTokens).toBe(1500);
    expect(usage?.stages[1].name).toBe("Outline Analysis");

    expect(usage?.stages[2].stageKey).toBe("social_captions");
    expect(usage?.stages[2].totalTokens).toBe(1050);
    expect(usage?.stages[2].name).toBe("Social Post & Captions");
  });
});
