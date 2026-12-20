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
        if (url === "/api/upload-presets") return Response.json([{
          name: "Daily", zone: "UTC", limit: null,
          intervals: [{name: "Morning", start: "08:00", gap: 30}],
        }]);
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

  it("uses another saved platform only for the same clip when a version is missing", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(Response.json({ content: [
      { clip_id: "clip-1", provider: "tiktok", title: "Other title", caption: "Saved caption", hashtags: ["one", "two"] },
      { clip_id: "clip-2", provider: "tiktok", caption: "Other version", hashtags: ["other"] },
      { clip_id: "clip-2", provider: "youtube", caption: "Exact version", hashtags: ["exact"] },
    ] }));
    render(
      <MatrixReviewDialog open onOpenChange={vi.fn()} taskId="task-1"
        clips={[makeClip("clip-1", 1), makeClip("clip-2", 2), makeClip("clip-3", 3)]}
        connections={connections} providers={providers} />,
    );
    expect(await screen.findByDisplayValue("Saved caption")).toBeInTheDocument();
    for (const value of ["Hook 1", "one, two", "Exact version", "exact", "Sample transcript for clip 3"]) {
      expect(screen.getByDisplayValue(value)).toBeInTheDocument();
    }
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

  it("queues the exact reordered YouTube times without server staggering", async () => {
    render(<MatrixReviewDialog open onOpenChange={vi.fn()} taskId="task-1"
      clips={[makeClip("clip-1",1),makeClip("clip-2",2)]} connections={[connections[0]]} providers={providers}/>);
    await screen.findByDisplayValue("Custom YT Title");
    fireEvent.click(screen.getByRole("button", { name: "Upload Planner" }));
    const option = await screen.findByRole("option", { name: "Daily" });
    fireEvent.change(option.parentElement!, { target: { value: "Daily" } });
    fireEvent.click(screen.getByRole("button", { name: "Move later Custom YT Title" }));
    fireEvent.click(screen.getByRole("button", { name: "Schedule on YouTube" }));
    await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/social/posts/batch", expect.anything()));
    const call = vi.mocked(fetch).mock.calls.find(([url]) => url === "/api/social/posts/batch")!;
    const body = JSON.parse(String(call[1]?.body));
    expect(body.stagger_seconds).toBe(0);
    expect(body.posts[0].youtube_native).toBe(true);
    expect(body.posts[0].scheduled_for).toContain("T08:30");
    expect(body.posts[1].scheduled_for).toContain("T08:00");
  });

  it("offers one-click Set all to Public and orders copy cards by Upload Planner sequence", async () => {
    const privateYt: SocialProviderStatus[] = [
      { ...providers[0]!, default_privacy_level: "private" },
    ];
    render(
      <MatrixReviewDialog
        open
        onOpenChange={vi.fn()}
        taskId="task-1"
        clips={[makeClip("clip-1", 1), makeClip("clip-2", 2)]}
        connections={[connections[0]!]}
        providers={privateYt}
      />,
    );
    await screen.findByDisplayValue("Custom YT Title");
    fireEvent.click(screen.getByRole("button", { name: "Upload Planner" }));
    const option = await screen.findByRole("option", { name: "Daily" });
    fireEvent.change(option.parentElement!, { target: { value: "Daily" } });

    // Submit blocked until all planned videos are public.
    const submit = screen.getByRole("button", { name: "Schedule on YouTube" });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getAllByRole("button", { name: "Set all to Public" })[0]!);
    await waitFor(() => expect(submit).toBeEnabled());

    // Reorder so clip-2 publishes first; Step 3 copy cards reflect planned order.
    fireEvent.click(screen.getByRole("button", { name: "Move later Custom YT Title" }));
    const copySection = document.getElementById("matrix-step-copy")!;
    const cardLabels = Array.from(copySection.querySelectorAll("span"))
      .map((el) => el.textContent)
      .filter((text) => text === "Clip 1" || text === "Clip 2");
    expect(cardLabels).toEqual(["Clip 2", "Clip 1"]);

    // Interval editor stays collapsed until toggled.
    expect(screen.queryByLabelText("Gap (min)")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Edit times" }));
    expect(screen.getByLabelText("Gap (min)")).toBeInTheDocument();
  });

  it("shows empty accounts guidance when no active connections exist", async () => {
    render(
      <MatrixReviewDialog
        open
        onOpenChange={vi.fn()}
        taskId="task-1"
        clips={[makeClip("clip-1", 1)]}
        connections={[]}
        providers={providers}
      />,
    );
    expect(await screen.findByText(/Connect YouTube, TikTok or Instagram/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /publish all/i })).toBeDisabled();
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
