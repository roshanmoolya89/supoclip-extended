import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { server } from "@/test/setup";
import { GenerateMoreClipsDialog } from "./generate-more-clips-dialog";

describe("GenerateMoreClipsDialog", () => {
  it("renders dialog with title, description, and input", () => {
    render(
      <GenerateMoreClipsDialog
        taskId="task-123"
        open={true}
        onOpenChange={vi.fn()}
        onClipsAdded={vi.fn()}
      />
    );

    expect(
      screen.getByText("Generate more clips from video")
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "The AI will inspect the video transcript and your existing clips to see if more standalone clips can be extracted."
      )
    ).toBeInTheDocument();
    expect(
      screen.getByPlaceholderText(/Focus on the discussion about pricing/i)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Find & generate clips/i })
    ).toBeInTheDocument();
  });

  it("handles successful generation of more clips", async () => {
    const user = userEvent.setup();
    const onClipsAdded = vi.fn().mockResolvedValue(undefined);
    const onOpenChange = vi.fn();

    server.use(
      http.post("/api/tasks/task-123/generate-more-clips", () => {
        return HttpResponse.json({
          can_generate: true,
          reason: "Found 1 new standalone moment.",
          clips_added: 1,
          clips: [{ id: "new-clip-1", filename: "clip_3.mp4" }],
        });
      })
    );

    render(
      <GenerateMoreClipsDialog
        taskId="task-123"
        open={true}
        onOpenChange={onOpenChange}
        onClipsAdded={onClipsAdded}
      />
    );

    const input = screen.getByPlaceholderText(/Focus on the discussion about pricing/i);
    await user.type(input, "Focus on the vault extraction");

    const submitBtn = screen.getByRole("button", { name: /Find & generate clips/i });
    await user.click(submitBtn);

    await waitFor(() => {
      expect(onClipsAdded).toHaveBeenCalled();
      expect(onOpenChange).toHaveBeenCalledWith(false);
    });
  });

  it("displays explanation alert when AI determines no more clips can be generated", async () => {
    const user = userEvent.setup();
    const onClipsAdded = vi.fn();

    server.use(
      http.post("/api/tasks/task-short/generate-more-clips", () => {
        return HttpResponse.json({
          can_generate: false,
          reason: "The existing clips already cover the entire 64-second video. No further standalone clips can be made.",
          clips_added: 0,
          clips: [],
        });
      })
    );

    render(
      <GenerateMoreClipsDialog
        taskId="task-short"
        open={true}
        onOpenChange={vi.fn()}
        onClipsAdded={onClipsAdded}
      />
    );

    const submitBtn = screen.getByRole("button", { name: /Find & generate clips/i });
    await user.click(submitBtn);

    await waitFor(() => {
      expect(
        screen.getByText("No more clips could be generated")
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          "The existing clips already cover the entire 64-second video. No further standalone clips can be made."
        )
      ).toBeInTheDocument();
    });

    expect(onClipsAdded).not.toHaveBeenCalled();
  });
});
