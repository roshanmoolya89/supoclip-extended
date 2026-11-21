import { render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import SourceBatchPage from "./page";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "batch-1" }),
  useRouter: () => ({ push: vi.fn() }),
}));

const batch = {
  source_title: "Long demo recording",
  source_duration_seconds: 7200,
  progress: 50,
  status: "processing",
  parts: [
    {
      task_id: "task-1",
      part_index: 0,
      start_seconds: 0,
      end_seconds: 3600,
      status: "completed",
      progress: 100,
      clips_count: 3,
    },
    {
      task_id: "task-2",
      part_index: 1,
      start_seconds: 3600,
      end_seconds: 7200,
      status: "completed",
      progress: 100,
      clips_count: 0,
    },
    {
      task_id: "task-3",
      part_index: 2,
      start_seconds: 7200,
      end_seconds: 10800,
      status: "queued",
      progress: 0,
      clips_count: 0,
    },
  ],
};

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(batch)));
});

it("shows how many clips each finished part produced", async () => {
  render(<SourceBatchPage />);

  expect(await screen.findByText("3 clips")).toBeInTheDocument();
  expect(screen.getByText("0 clips")).toBeInTheDocument();
  expect(screen.getAllByText(/^\d+ clips?$/)).toHaveLength(2);
});
