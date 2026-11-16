import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TokenIndicator } from "./token-indicator";
import { TooltipProvider } from "@/components/ui/tooltip";
import type { WorkflowPlan } from "@/lib/workflows";

function renderWithTooltip(ui: React.ReactElement) {
  return render(<TooltipProvider>{ui}</TooltipProvider>);
}

describe("TokenIndicator", () => {
  it("renders nothing when plan is null or stats are absent", () => {
    const { container } = renderWithTooltip(<TokenIndicator plan={null} />);
    expect(container.firstChild).toBeNull();

    const emptyPlan: WorkflowPlan = { version: "v1", workflow: "highlights" };
    const { container: container2 } = renderWithTooltip(<TokenIndicator plan={emptyPlan} />);
    expect(container2.firstChild).toBeNull();
  });

  it("renders nothing when total tokens and calls are zero", () => {
    const plan: WorkflowPlan = {
      version: "v1",
      workflow: "highlights",
      stats: { llm_calls: 0, stages: {} },
    };
    const { container } = renderWithTooltip(<TokenIndicator plan={plan} />);
    expect(container.firstChild).toBeNull();
  });

  it("renders token indicator badge when stats are present", () => {
    const plan: WorkflowPlan = {
      version: "v1",
      workflow: "series",
      stats: {
        llm_calls: 2,
        stages: {
          outline: { calls: 1, input_tokens: 1200, output_tokens: 300 },
          series_draft: { calls: 1, input_tokens: 4500, output_tokens: 1500 },
        },
      },
    };

    renderWithTooltip(<TokenIndicator plan={plan} />);
    const trigger = screen.getByRole("button", { name: /token expenditure/i });
    expect(trigger).toBeInTheDocument();
    // 7500 tokens -> formatted as 7.5k tokens
    expect(trigger).toHaveTextContent("7.5k tokens");
  });

  it("renders with explicit usage object", () => {
    const usage = {
      totalTokens: 1420,
      inputTokens: 1000,
      outputTokens: 420,
      llmCalls: 1,
      stages: [
        {
          name: "Social Post & Captions",
          stageKey: "social_captions",
          calls: 1,
          inputTokens: 1000,
          outputTokens: 420,
          totalTokens: 1420,
        },
      ],
    };

    renderWithTooltip(<TokenIndicator usage={usage} />);
    const trigger = screen.getByRole("button", { name: /token expenditure/i });
    expect(trigger).toBeInTheDocument();
    expect(trigger).toHaveTextContent("1.4k tokens");
  });
});
