import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { server } from "@/test/setup";
import { ClipSocialCopy } from "./clip-social-copy";
import type { ClipSocialContent } from "@/lib/campaigns";

const sampleContent: ClipSocialContent[] = [
  {
    id: "sc-1",
    user_id: "user-1",
    task_id: "task-123",
    clip_id: "clip-abc",
    provider: "youtube",
    title: "10x Productivity Secret",
    caption: "Stop doing busywork. Focus on the high leverage actions.",
    hashtags: ["productivity", "entrepreneur", "focus"],
    mentions: {},
    unresolved: [],
    warnings: [],
    stale: false,
  },
  {
    id: "sc-2",
    user_id: "user-1",
    task_id: "task-123",
    clip_id: "clip-abc",
    provider: "tiktok",
    title: "",
    caption: "The one habit that changes everything in 2026.",
    hashtags: ["fyp", "mindset"],
    mentions: {},
    unresolved: [],
    warnings: [],
    stale: false,
  },
];

describe("ClipSocialCopy", () => {
  it("renders platforms, title, caption, and hashtags from initialContent", () => {
    render(
      <ClipSocialCopy
        taskId="task-123"
        clipId="clip-abc"
        initialContent={sampleContent}
      />
    );

    expect(screen.getByText("Post copy & captions")).toBeInTheDocument();
    expect(screen.getByText("2 platforms")).toBeInTheDocument();
    expect(screen.getByText("10x Productivity Secret")).toBeInTheDocument();
    expect(
      screen.getByText("Stop doing busywork. Focus on the high leverage actions.")
    ).toBeInTheDocument();
    expect(screen.getByText("#productivity")).toBeInTheDocument();
    expect(screen.getByText("#entrepreneur")).toBeInTheDocument();
    expect(screen.getByText("#focus")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Copy caption & hashtags/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Copy hashtags/i })).toBeInTheDocument();
  });

  it("switches platforms when clicking a platform tab", async () => {
    const user = userEvent.setup();
    render(
      <ClipSocialCopy
        taskId="task-123"
        clipId="clip-abc"
        initialContent={sampleContent}
      />
    );

    const tiktokTab = screen.getByRole("tab", { name: /TikTok/i });
    await user.click(tiktokTab);

    expect(
      screen.getByText("The one habit that changes everything in 2026.")
    ).toBeInTheDocument();
    expect(screen.getByText("#fyp")).toBeInTheDocument();
    expect(screen.getByText("#mindset")).toBeInTheDocument();
    expect(screen.queryByText("10x Productivity Secret")).not.toBeInTheDocument();
  });

  it("copies combined caption and hashtags to clipboard", async () => {
    const user = userEvent.setup();
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: writeTextMock },
      configurable: true,
    });

    render(
      <ClipSocialCopy
        taskId="task-123"
        clipId="clip-abc"
        initialContent={sampleContent}
      />
    );

    const copyBtn = screen.getByRole("button", { name: /Copy caption & hashtags/i });
    await user.click(copyBtn);

    expect(writeTextMock).toHaveBeenCalledWith(
      "10x Productivity Secret\n\nStop doing busywork. Focus on the high leverage actions.\n\n#productivity #entrepreneur #focus"
    );
  });

  it("copies hashtags only to clipboard", async () => {
    const user = userEvent.setup();
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: writeTextMock },
      configurable: true,
    });

    render(
      <ClipSocialCopy
        taskId="task-123"
        clipId="clip-abc"
        initialContent={sampleContent}
      />
    );

    const hashtagsBtn = screen.getByRole("button", { name: /Copy hashtags/i });
    await user.click(hashtagsBtn);

    expect(writeTextMock).toHaveBeenCalledWith("#productivity #entrepreneur #focus");
  });

  it("renders empty state with generate caption button when no content exists", async () => {
    server.use(
      http.get("/api/tasks/task-empty/social-content", () =>
        HttpResponse.json({ content: [] })
      )
    );

    render(<ClipSocialCopy taskId="task-empty" clipId="clip-none" />);

    await waitFor(() => {
      expect(
        screen.getByText("No social captions generated yet for this clip.")
      ).toBeInTheDocument();
    });

    expect(screen.getByRole("button", { name: /Generate caption/i })).toBeInTheDocument();
  });

  it("generates caption on demand and refreshes content", async () => {
    const user = userEvent.setup();
    let generated = false;

    server.use(
      http.get("/api/tasks/task-gen/social-content", () => {
        if (!generated) return HttpResponse.json({ content: [] });
        return HttpResponse.json({ content: sampleContent });
      }),
      http.post("/api/social/captions", () => {
        generated = true;
        return HttpResponse.json({ ok: true });
      })
    );

    render(<ClipSocialCopy taskId="task-gen" clipId="clip-1" />);

    await waitFor(() => {
      expect(
        screen.getByText("No social captions generated yet for this clip.")
      ).toBeInTheDocument();
    });

    const genBtn = screen.getByRole("button", { name: /Generate caption/i });
    await user.click(genBtn);

    await waitFor(() => {
      expect(screen.getByText("10x Productivity Secret")).toBeInTheDocument();
    });
  });
});
