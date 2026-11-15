import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MatrixReviewDialog } from "./matrix-review-dialog";
import type { WallClip } from "./clip-wall";
import type { SocialConnection, SocialProviderStatus } from "@/lib/social";

vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), loading: vi.fn() } }));

function makeClip(id: string, order: number): WallClip {
  return {
    id,
    filename: `${id}.mp4`,
    start_time: "00:00",
    end_time: "00:30",
    duration: 30,
    text: "Sample transcript for clip " + order,
    relevance_score: 1,
    clip_order: order,
    video_url: `/tasks/task-1/clips/${id}/file`,
    virality_score: 0,
    hook_score: 0,
    engagement_score: 0,
    value_score: 0,
    shareability_score: 0,
    hook_type: null,
    hook_title: `Hook ${order}`,
  };
}

const connections: SocialConnection[] = [
  {
    id: "conn-yt",
    provider: "youtube",
    external_account_id: "yt-1",
    display_name: "YouTube Channel",
    username: null,
    avatar_url: null,
    token_expires_at: null,
    status: "active",
    last_error: null,
    created_at: null,
  },
  {
    id: "conn-tt",
    provider: "tiktok",
    external_account_id: "tt-1",
    display_name: "TikTok Account",
    username: null,
    avatar_url: null,
    token_expires_at: null,
    status: "active",
    last_error: null,
    created_at: null,
  },
];

const providers: SocialProviderStatus[] = [
  {
    provider: "youtube",
    display_name: "YouTube Shorts",
    configured: true,
    supported_privacy_levels: ["public", "unlisted", "private"],
    default_privacy_level: "public",
    setup_hint: null,
  },
  {
    provider: "tiktok",
    display_name: "TikTok",
    configured: true,
    supported_privacy_levels: ["public", "private"],
    default_privacy_level: "private",
    setup_hint: null,
  },
];

describe("MatrixReviewDialog", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/social-content")) {
          return Response.json({
            content: [
              {
                id: "sc-1",
                task_id: "task-1",
                clip_id: "clip-1",
                provider: "youtube",
                title: "Custom YT Title",
                caption: "Custom YT Caption",
                hashtags: ["shorts", "podcast"],
                stale: false,
                unresolved: [],
              },
            ],
          });
        }
        if (url.includes("/social/posts/batch")) {
          return Response.json({
            accepted: [{ id: "post-1", status: "queued", clip_id: "clip-1", scheduled: false }],
            failed: [],
            total: 1,
          });
        }
        return Response.json({});
      }),
    );
  });

  it("renders rows for selected clips and connected accounts", async () => {
    const clips = [makeClip("clip-1", 1)];
    render(
      <MatrixReviewDialog
        open={true}
        onOpenChange={vi.fn()}
        taskId="task-1"
        clips={clips}
        connections={connections}
        providers={providers}
      />,
    );

    // Dialog title
    expect(screen.getByText("Review & Publish Clips")).toBeInTheDocument();
    expect(screen.getByText("1 clip(s) selected")).toBeInTheDocument();

    // Connected accounts are rendered
    expect(screen.getAllByText("YouTube Shorts").length).toBeGreaterThan(0);
    expect(screen.getAllByText("TikTok").length).toBeGreaterThan(0);

    // Pre-filled custom content from social-content endpoint
    await waitFor(() => {
      expect(screen.getByDisplayValue("Custom YT Title")).toBeInTheDocument();
    });
  });

  it("warns about unresolved mention placeholders and blocks publishing", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/social-content")) {
          return Response.json({
            content: [
              {
                id: "sc-1",
                task_id: "task-1",
                clip_id: "clip-1",
                provider: "youtube",
                title: "YT Title",
                caption: "With unresolved {{mention.youtube}}",
                hashtags: [],
                stale: false,
                unresolved: ["{{mention.youtube}}"],
              },
            ],
          });
        }
        return Response.json({});
      }),
    );

    const clips = [makeClip("clip-1", 1)];
    render(
      <MatrixReviewDialog
        open={true}
        onOpenChange={vi.fn()}
        taskId="task-1"
        clips={clips}
        connections={[connections[0]!]}
        providers={providers}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Missing mention")).toBeInTheDocument();
    });

    const publishBtn = screen.getByRole("button", { name: /publish all/i });
    expect(publishBtn).toBeDisabled();
  });

  it("allows submitting batch posts when valid", async () => {
    const clips = [makeClip("clip-1", 1)];
    const onPublished = vi.fn();
    render(
      <MatrixReviewDialog
        open={true}
        onOpenChange={vi.fn()}
        taskId="task-1"
        clips={clips}
        connections={[connections[0]!]}
        providers={providers}
        onPublished={onPublished}
      />,
    );

    await waitFor(() => {
      expect(screen.getByDisplayValue("Custom YT Title")).toBeInTheDocument();
    });

    const publishBtn = screen.getByRole("button", { name: /publish all/i });
    expect(publishBtn).toBeEnabled();
    fireEvent.click(publishBtn);

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/social/posts/batch",
        expect.objectContaining({
          method: "POST",
          headers: { "Content-Type": "application/json" },
        }),
      );
    });
  });
});
