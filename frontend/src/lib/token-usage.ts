import type { WorkflowPlan } from "./workflows";

export interface TokenStageStats {
  name: string;
  stageKey: string;
  calls: number;
  inputTokens: number;
  outputTokens: number;
  totalTokens: number;
  seconds?: number;
}

export interface AggregatedTokenUsage {
  totalTokens: number;
  inputTokens: number;
  outputTokens: number;
  llmCalls: number;
  stages: TokenStageStats[];
}

export const STAGE_NAME_MAP: Record<string, string> = {
  outline: "Outline Analysis",
  outline_windows: "Window Analysis",
  outline_repair: "Outline Repair",
  draft: "Clip Drafting",
  draft_repair: "Draft Repair",
  series_draft: "Series Arc Drafting",
  series_draft_repair: "Series Repair",
  recap_draft: "Recap Drafting",
  recap_draft_repair: "Recap Repair",
  trailer_draft: "Trailer Drafting",
  trailer_draft_repair: "Trailer Repair",
  critique: "Evaluation & Scoring",
  social_captions: "Social Post & Captions",
  other: "Other Passes",
};

/**
 * Format a token count into a compact string:
 * - 0 -> "0"
 * - 850 -> "850"
 * - 1,400 -> "1.4k"
 * - 24,000 -> "24k"
 * - 1,200,000 -> "1.2M"
 */
export function formatTokenCount(count: number): string {
  if (!Number.isFinite(count) || count <= 0) return "0";
  if (count < 1000) return String(Math.round(count));
  if (count < 1000000) {
    const k = count / 1000;
    return `${k >= 100 ? Math.round(k) : Number(k.toFixed(1))}k`;
  }
  const m = count / 1000000;
  return `${Number(m.toFixed(1))}M`;
}

/**
 * Format a token count as an exact locale integer: e.g. 1,450.
 */
export function formatTokenNumber(count: number, locale = "en"): string {
  if (!Number.isFinite(count) || count < 0) return "0";
  return new Intl.NumberFormat(locale).format(Math.round(count));
}

/**
 * Extract and aggregate token usage from workflow_plan.stats.
 * Returns null if no stats are present or if total tokens and calls are zero.
 */
export function extractTokenUsage(
  plan: WorkflowPlan | null | undefined
): AggregatedTokenUsage | null {
  const stats = plan?.stats;
  if (!stats) return null;

  const rawStages = stats.stages ?? {};
  let totalInput = 0;
  let totalOutput = 0;
  const stages: TokenStageStats[] = [];

  for (const [key, stageData] of Object.entries(rawStages)) {
    if (!stageData || typeof stageData !== "object") continue;
    const inputTokens = Math.max(0, Math.round(stageData.input_tokens ?? 0));
    const outputTokens = Math.max(0, Math.round(stageData.output_tokens ?? 0));
    const calls = Math.max(0, Math.round(stageData.calls ?? 0));
    const seconds = stageData.seconds !== undefined ? Number(stageData.seconds) : undefined;
    const stageTotal = inputTokens + outputTokens;

    totalInput += inputTokens;
    totalOutput += outputTokens;

    stages.push({
      name: STAGE_NAME_MAP[key] ?? key.replace(/_/g, " "),
      stageKey: key,
      calls,
      inputTokens,
      outputTokens,
      totalTokens: stageTotal,
      seconds,
    });
  }

  // Sort stages descending by totalTokens
  stages.sort((a, b) => b.totalTokens - a.totalTokens);

  const totalTokens = totalInput + totalOutput;
  const llmCalls = stats.llm_calls ?? stages.reduce((acc, s) => acc + s.calls, 0);

  if (totalTokens === 0 && llmCalls === 0) {
    return null;
  }

  return {
    totalTokens,
    inputTokens: totalInput,
    outputTokens: totalOutput,
    llmCalls,
    stages,
  };
}
