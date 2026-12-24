import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ExportPage from "./page";

vi.mock("@/lib/auth-client", () => ({
  useSession: () => ({ data: { user: { id: "user-1", name: "Alex" } }, isPending: false }),
}));
vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));
vi.mock("@/lib/clip-export", () => ({
  triggerFileDownload: vi.fn(),
}));

describe("ExportPage", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === "/api/tasks/") {
          return Response.json({
            tasks: [
              {
                id: "t1",
                user_id: "user-1",
                source_id: "s1",
                source_title: "Founder Talk",
                campaign_id: "c1",
                source_type: "youtube",
                status: "completed",
                clips_count: 4,
                created_at: "2026-12-01T00:00:00Z",
                updated_at: "2026-12-01T00:00:00Z",
              },
              {
                id: "t2",
                user_id: "user-1",
                source_id: "s2",
                source_title: "Unassigned Video",
                campaign_id: null,
                source_type: "upload",
                status: "completed",
                clips_count: 2,
                created_at: "2026-12-02T00:00:00Z",
                updated_at: "2026-12-02T00:00:00Z",
              },
            ],
          });
        }
        if (url === "/api/campaigns") {
          return Response.json({
            campaigns: [{ id: "c1", name: "Launch Q4" }],
          });
        }
        if (url.includes("/campaign-export/zip/preflight")) {
          return Response.json({
            filename: "launch-pack-campaign-package.zip",
            clip_count: 4,
            has_campaign_content: true,
            total_bytes: 1024,
          });
        }
        return Response.json({});
      }),
    );
  });

  it("shows minimal video list with title, clip count, and campaign and exports with chosen structure", async () => {
    render(<ExportPage />);

    expect(await screen.findByText("Founder Talk")).toBeInTheDocument();
    expect(screen.getByText("4 videos")).toBeInTheDocument();
    expect(screen.getAllByText("Launch Q4").length).toBeGreaterThan(0);
    expect(screen.getByText("Unassigned Video")).toBeInTheDocument();

    // Switch folder structure to grouped and provide custom main folder name
    fireEvent.click(screen.getByRole("button", { name: /Videos & docs/i }));
    fireEvent.change(screen.getByPlaceholderText("Video title (default)"), {
      target: { value: "Launch Pack" },
    });

    const exportButtons = screen.getAllByRole("button", { name: "Export ZIP" });
    fireEvent.click(exportButtons[0]!);

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/tasks/t1/campaign-export/zip/preflight?structure=grouped&folder_name=Launch+Pack",
        expect.anything(),
      );
    });
  });

  it("filters list by campaign", async () => {
    render(<ExportPage />);
    expect(await screen.findByText("Founder Talk")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Campaign"), {
      target: { value: "uncategorized" },
    });
    expect(screen.queryByText("Founder Talk")).not.toBeInTheDocument();
    expect(screen.getByText("Unassigned Video")).toBeInTheDocument();
  });
});
