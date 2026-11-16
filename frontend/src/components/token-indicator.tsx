"use client";

import { useTranslations } from "next-intl";
import { Sparkles } from "lucide-react";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  extractTokenUsage,
  formatTokenCount,
  formatTokenNumber,
  type AggregatedTokenUsage,
} from "@/lib/token-usage";
import type { WorkflowPlan } from "@/lib/workflows";

interface TokenIndicatorProps {
  plan?: WorkflowPlan | null;
  usage?: AggregatedTokenUsage | null;
  className?: string;
  locale?: string;
}

export function TokenIndicator({
  plan,
  usage: explicitUsage,
  className = "",
  locale = "en",
}: TokenIndicatorProps) {
  const t = useTranslations("task.tokenUsage");
  const usage = explicitUsage ?? extractTokenUsage(plan);

  if (!usage || usage.totalTokens <= 0) {
    return null;
  }

  const formattedTotal = formatTokenCount(usage.totalTokens);
  const exactTotal = formatTokenNumber(usage.totalTokens, locale);
  const exactInput = formatTokenNumber(usage.inputTokens, locale);
  const exactOutput = formatTokenNumber(usage.outputTokens, locale);

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={t("tooltipTitle")}
          className={`flex cursor-default items-center gap-1.5 tabular-nums text-xs text-muted-foreground hover:text-foreground transition-colors ${className}`}
        >
          <Sparkles className="size-3.5 text-amber-500 shrink-0" aria-hidden />
          <span>{t("indicator", { count: formattedTotal })}</span>
        </button>
      </TooltipTrigger>
      <TooltipContent className="max-w-xs space-y-2 p-3 text-xs">
        <div className="flex items-center justify-between border-b pb-1.5 font-semibold">
          <span>{t("tooltipTitle")}</span>
          <span className="tabular-nums text-foreground">{exactTotal}</span>
        </div>
        <div className="space-y-1 text-muted-foreground">
          <div className="flex justify-between">
            <span>{t("inputTokens", { count: exactInput })}</span>
          </div>
          <div className="flex justify-between">
            <span>{t("outputTokens", { count: exactOutput })}</span>
          </div>
          {usage.llmCalls > 0 && (
            <div className="flex justify-between border-t pt-1 text-[11px]">
              <span>{t("llmCalls", { count: usage.llmCalls })}</span>
            </div>
          )}
        </div>
        {usage.stages.length > 0 && (
          <div className="border-t pt-1.5 space-y-1">
            <div className="text-[11px] font-medium text-foreground">{t("stagesTitle")}</div>
            <div className="max-h-36 overflow-y-auto space-y-1 pr-1 text-[11px]">
              {usage.stages.map((stage) => (
                <div key={stage.stageKey} className="flex justify-between text-muted-foreground">
                  <span className="truncate pr-2">{stage.name}</span>
                  <span className="tabular-nums font-mono shrink-0">
                    {formatTokenNumber(stage.totalTokens, locale)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </TooltipContent>
    </Tooltip>
  );
}
