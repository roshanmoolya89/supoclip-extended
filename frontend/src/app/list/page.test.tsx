import { TooltipProvider } from "@/components/ui/tooltip";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import ListPage from "./page";

vi.mock("@/lib/auth-client", () => ({
  useSession: () => ({ data: { user: { id: "user-1" } }, isPending: false }),
}));

const tasks = [
  {
    id: "old-cut",
    user_id: "user-1",
    source_id: "source-old",
    source_title: "Podcast",
    source_type: "youtube",
    source_url: "https://youtu.be/dQw4w9WgXcQ",
    status: "completed",
    clips_count: 3,
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z",
  },
  {
    id: "standup",
    user_id: "user-1",
    source_id: "source-standup",
    source_title: "Weekly standup",
    source_type: "youtube",
    source_url: "https://www.youtube.com/watch?v=abcdefghijk",
    status: "completed",
    clips_count: 1,
    created_at: "2026-10-03T00:00:00Z",
    updated_at: "2026-10-03T00:00:00Z",
  },
  {
    id: "new-cut",
    campaign_id: "launch",
    user_id: "user-1",
    source_id: "source-new",
    source_title: "Podcast (recut)",
    source_type: "youtube",
    source_url: "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    status: "completed",
    clips_count: 4,
    created_at: "2026-10-04T00:00:00Z",
    updated_at: "2026-10-04T00:00:00Z",
  },
];

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => url === "/api/campaigns"
    ? Response.json({ campaigns: [{ id: "launch", name: "Launch" }, { id: "next", name: "Upcoming" }] })
    : Response.json({ tasks })));
});

it("groups repeat runs of the same original video", async () => {
  render(<ListPage />, { wrapper: TooltipProvider });

  expect(await screen.findByRole("link", { name: /Podcast \(recut\)/ })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { level: 2, name: "Podcast (recut)" })).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "By video" }));

  const headings = screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
  expect(headings).toEqual(["Podcast", "Weekly standup"]);
  expect(screen.queryByText("2 generations")).not.toBeInTheDocument();

  const links = screen.getAllByRole("link")
    .map((link) => link.getAttribute("href"))
    .filter((href) => href?.startsWith("/tasks/"));
  expect(links).toEqual(["/tasks/new-cut", "/tasks/old-cut", "/tasks/standup"]);
});

it("filters by every saved campaign and selects only matching generations", async () => {
  render(<ListPage />, { wrapper: TooltipProvider });
  const menu = await screen.findByRole("combobox", { name: "Filter by category" });
  expect(menu).toHaveDisplayValue("All categories");
  expect(await screen.findByRole("option", { name: "Upcoming" })).toBeInTheDocument();
  fireEvent.change(menu, { target: { value: "launch" } });
  expect(screen.getByRole("tab", { name: /Ready 1/ })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /Weekly standup/ })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("checkbox", { name: "Select all generations" }));
  expect(screen.getByText("1 of 1 selected")).toBeInTheDocument();
  fireEvent.change(menu, { target: { value: "next" } });
  expect(screen.getByRole("checkbox", { name: "Select all generations" })).toBeDisabled();
  expect(screen.queryByText("1 of 1 selected")).not.toBeInTheDocument();
  fireEvent.change(menu, { target: { value: "none" } });
  fireEvent.change(screen.getByRole("textbox", { name: "Search generations" }), { target: { value: "Podcast" } });
  expect(screen.getByRole("link", { name: /Podcast/ })).toHaveAttribute("href", "/tasks/old-cut");
  fireEvent.change(menu, { target: { value: "" } });
  expect(screen.getAllByRole("link", { name: /Podcast/ })).toHaveLength(2);
});
