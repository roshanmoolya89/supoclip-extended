import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import CampaignsSettingsPage from "./page";
import type { Campaign } from "@/lib/campaigns";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const mockCampaigns: Campaign[] = [
  {
    id: "camp-1",
    name: "Misfitz Summer Launch",
    description: "Gaming clips with burned-in subtitles and sponsor overlay",
    is_default: true,
    platforms: ["youtube", "tiktok", "instagram"],
    rules: {
      video_rules: {
        output_format: "vertical_fit",
        clip_length: "campaign",
        instructions: "Pick the funniest chaotic moments",
        creator_overlay: "misfitz",
      },
      subtitle_rules: {
        caption_template: "misfitz_campaign",
        font_family: "Montserrat",
        font_size: 28,
        font_color: "#FFFF00",
      },
      tone: "energetic and hilarious",
      hashtag_rules: {
        required: ["misfitz", "gaming"],
        max_count: 5,
      },
    },
    platform_overrides: {
      youtube: {
        caption_structure: "Watch till the end! #Shorts",
        hashtags: ["Shorts"],
      },
    },
    created_at: "2026-11-01T00:00:00Z",
    updated_at: "2026-11-01T00:00:00Z",
  },
];

let campaignsData: Campaign[];
let postedPayloads: unknown[];
let patchedPayloads: Array<{ id: string; body: unknown }>;
let defaultCalls: string[];
let deletedIds: string[];

function setupFetch() {
  campaignsData = [...mockCampaigns];
  postedPayloads = [];
  patchedPayloads = [];
  defaultCalls = [];
  deletedIds = [];

  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";

    if (url === "/api/campaigns" && method === "GET") {
      return Response.json({ campaigns: campaignsData });
    }

    if (url === "/api/campaigns" && method === "POST") {
      const body = JSON.parse(String(init?.body));
      postedPayloads.push(body);
      const created: Campaign = {
        id: `camp-${Date.now()}`,
        name: body.name,
        description: body.description ?? null,
        is_default: body.is_default ?? false,
        platforms: body.platforms ?? [],
        rules: body.rules ?? {},
        platform_overrides: body.platform_overrides ?? {},
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      campaignsData.push(created);
      return Response.json({ campaign: created });
    }

    if (url.startsWith("/api/campaigns/") && url.endsWith("/default") && method === "POST") {
      const id = url.split("/")[3];
      defaultCalls.push(id);
      campaignsData = campaignsData.map((c) => ({
        ...c,
        is_default: c.id === id,
      }));
      return Response.json({ ok: true });
    }

    if (url.startsWith("/api/campaigns/") && method === "PATCH") {
      const id = url.split("/")[3];
      const body = JSON.parse(String(init?.body));
      patchedPayloads.push({ id, body });
      campaignsData = campaignsData.map((c) => (c.id === id ? { ...c, ...body } : c));
      return Response.json({ campaign: { id, ...body } });
    }

    if (url.startsWith("/api/campaigns/") && method === "DELETE") {
      const id = url.split("/")[3];
      deletedIds.push(id);
      campaignsData = campaignsData.filter((c) => c.id !== id);
      return Response.json({ ok: true });
    }

    if (url === "/api/campaigns/extract-rules" && method === "POST") {
      return Response.json({
        extracted: {
          name: "Extracted Brand Campaign",
          description: "Auto-extracted campaign brief",
          platforms: ["tiktok", "instagram"],
          rules: {
            video_rules: {
              output_format: "vertical",
              clip_length: "30_to_60",
              instructions: "Focus on educational insights",
              creator_overlay: "partner_logo",
            },
            subtitle_rules: {
              caption_template: "headline_bold",
              font_family: "Inter",
              font_size: 24,
              font_color: "#FFFFFF",
            },
            tone: "professional yet engaging",
            hashtag_rules: {
              required: ["edutech", "learnfast"],
              max_count: 4,
            },
          },
        },
      });
    }

    return Response.json({});
  }));
}

describe("CampaignsSettingsPage", () => {
  beforeEach(() => {
    setupFetch();
    vi.spyOn(window, "confirm").mockImplementation(() => true);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("renders existing campaigns with badges and default indicator", async () => {
    render(<CampaignsSettingsPage />);

    expect(await screen.findByText("Misfitz Summer Launch")).toBeInTheDocument();
    expect(screen.getByText("Default")).toBeInTheDocument();
    expect(screen.getByText("YouTube Shorts")).toBeInTheDocument();
    expect(screen.getByText("TikTok")).toBeInTheDocument();
    expect(screen.getByText("Instagram Reels")).toBeInTheDocument();
  });

  it("creates a new campaign with unified video rules and subtitle rules", async () => {
    render(<CampaignsSettingsPage />);

    await screen.findByText("Misfitz Summer Launch");
    fireEvent.click(screen.getByRole("button", { name: /new campaign/i }));

    expect(await screen.findByText(/new campaign/i)).toBeInTheDocument();

    // Fill basic details
    fireEvent.change(screen.getByLabelText(/^name$/i), {
      target: { value: "Podcast Highlights Season 2" },
    });
    fireEvent.change(screen.getByLabelText(/^description/i), {
      target: { value: "Best interview moments with subtitles" },
    });

    // Fill video rules
    fireEvent.change(screen.getByLabelText(/layout \/ framing/i), {
      target: { value: "vertical_fit" },
    });
    fireEvent.change(screen.getByLabelText(/clip duration/i), {
      target: { value: "campaign" },
    });
    fireEvent.change(screen.getByLabelText(/ai clipping instructions/i), {
      target: { value: "Extract punchy punchlines and intense debates" },
    });
    fireEvent.change(screen.getByLabelText(/branding \/ creator overlay/i), {
      target: { value: "podcast_watermark" },
    });

    // Fill subtitle rules
    fireEvent.change(screen.getByLabelText(/subtitle template/i), {
      target: { value: "karaoke_pop" },
    });
    fireEvent.change(screen.getByLabelText(/font family/i), {
      target: { value: "Roboto" },
    });
    fireEvent.change(screen.getByLabelText(/accent color/i), {
      target: { value: "#00FFCC" },
    });

    // Fill social copy tone & hashtags
    fireEvent.change(screen.getByLabelText(/^tone$/i), {
      target: { value: "witty and fast" },
    });
    fireEvent.change(screen.getByLabelText(/required hashtags/i), {
      target: { value: "#podcast, #interview" },
    });

    // Save
    fireEvent.click(screen.getByRole("button", { name: /save campaign/i }));

    await waitFor(() => {
      expect(postedPayloads.length).toBe(1);
    });

    const payload = postedPayloads[0] as Record<string, unknown>;
    expect(payload.name).toBe("Podcast Highlights Season 2");
    expect(payload.description).toBe("Best interview moments with subtitles");

    const rules = payload.rules as Record<string, unknown>;
    expect(rules.video_rules).toEqual({
      output_format: "vertical_fit",
      clip_length: "campaign",
      instructions: "Extract punchy punchlines and intense debates",
      creator_overlay: "podcast_watermark",
    });
    expect(rules.subtitle_rules).toEqual({
      caption_template: "karaoke_pop",
      font_family: "Roboto",
      font_color: "#00FFCC",
    });
    expect(rules.tone).toBe("witty and fast");
    expect((rules.hashtag_rules as Record<string, unknown>).required).toEqual(["podcast", "interview"]);
  });

  it("extracts video rules and social rules from AI brief", async () => {
    render(<CampaignsSettingsPage />);

    await screen.findByText("Misfitz Summer Launch");
    fireEvent.click(screen.getByRole("button", { name: /new campaign/i }));

    const briefInput = screen.getByPlaceholderText(/paste the complete campaign brief/i);
    fireEvent.change(briefInput, {
      target: {
        value: "We are launching an EduTech campaign. Format: 9:16 vertical crop, 30-60s length. Captions: headline bold style in Inter font. Hashtags: #edutech #learnfast.",
      },
    });

    const extractBtn = screen.getByRole("button", { name: /extract with ai/i });
    fireEvent.click(extractBtn);

    await waitFor(() => {
      expect((screen.getByLabelText(/^name$/i) as HTMLInputElement).value).toBe(
        "Extracted Brand Campaign",
      );
    });

    // Verify video rules were populated from extracted brief
    expect((screen.getByLabelText(/layout \/ framing/i) as HTMLSelectElement).value).toBe("vertical");
    expect((screen.getByLabelText(/clip duration/i) as HTMLSelectElement).value).toBe("30_to_60");
    expect((screen.getByLabelText(/ai clipping instructions/i) as HTMLTextAreaElement).value).toBe(
      "Focus on educational insights",
    );
    expect((screen.getByLabelText(/branding \/ creator overlay/i) as HTMLInputElement).value).toBe(
      "partner_logo",
    );

    // Verify subtitle rules were populated
    expect((screen.getByLabelText(/subtitle template/i) as HTMLInputElement).value).toBe("headline_bold");
    expect((screen.getByLabelText(/font family/i) as HTMLInputElement).value).toBe("Inter");
    expect((screen.getByLabelText(/accent color/i) as HTMLInputElement).value).toBe("#FFFFFF");
  });

  it("edits an existing campaign and updates its video rules", async () => {
    render(<CampaignsSettingsPage />);

    await screen.findByText("Misfitz Summer Launch");
    fireEvent.click(screen.getByRole("button", { name: /edit/i }));

    expect(await screen.findByText(/edit campaign/i)).toBeInTheDocument();
    expect((screen.getByLabelText(/^name$/i) as HTMLInputElement).value).toBe(
      "Misfitz Summer Launch",
    );
    expect((screen.getByLabelText(/layout \/ framing/i) as HTMLSelectElement).value).toBe("vertical_fit");
    expect((screen.getByLabelText(/subtitle template/i) as HTMLInputElement).value).toBe(
      "misfitz_campaign",
    );

    // Modify video instructions
    fireEvent.change(screen.getByLabelText(/ai clipping instructions/i), {
      target: { value: "Updated: Only choose fails and clutches" },
    });

    fireEvent.click(screen.getByRole("button", { name: /save campaign/i }));

    await waitFor(() => {
      expect(patchedPayloads.length).toBe(1);
    });

    expect(patchedPayloads[0].id).toBe("camp-1");
    const updatedRules = (patchedPayloads[0].body as Record<string, unknown>).rules as Record<string, unknown>;
    expect((updatedRules.video_rules as Record<string, unknown>).instructions).toBe(
      "Updated: Only choose fails and clutches",
    );
  });

  it("deletes a campaign when confirmed", async () => {
    render(<CampaignsSettingsPage />);

    await screen.findByText("Misfitz Summer Launch");
    fireEvent.click(screen.getByRole("button", { name: /delete/i }));

    await waitFor(() => {
      expect(deletedIds).toContain("camp-1");
    });
  });

  it("supports configuring expanded built-in platforms and custom platform overrides", async () => {
    render(<CampaignsSettingsPage />);

    await screen.findByText("Misfitz Summer Launch");
    fireEvent.click(screen.getByRole("button", { name: /new campaign/i }));

    expect(await screen.findByText(/new campaign/i)).toBeInTheDocument();

    // Fill name
    fireEvent.change(screen.getByLabelText(/^name$/i), {
      target: { value: "Multi-Platform Omni Campaign" },
    });

    // Check X and LinkedIn
    const xCheckbox = screen.getByRole("checkbox", { name: /X \(Twitter\)/i });
    const linkedInCheckbox = screen.getByRole("checkbox", { name: /LinkedIn/i });
    fireEvent.click(xCheckbox);
    fireEvent.click(linkedInCheckbox);

    // Add a custom platform "newsletter"
    const customInput = screen.getByPlaceholderText(/custom platform/i);
    fireEvent.change(customInput, { target: { value: "newsletter" } });
    fireEvent.click(screen.getByRole("button", { name: /add platform/i }));

    // Verify custom platform badge appears
    expect(screen.getByRole("button", { name: /remove newsletter/i })).toBeInTheDocument();

    // Set overrides for X and newsletter
    const xCaption = document.getElementById("x-caption") as HTMLTextAreaElement;
    expect(xCaption).toBeTruthy();
    fireEvent.change(xCaption, { target: { value: "Punchy short take: {clip_text}" } });

    const xHashtags = document.getElementById("x-hashtags") as HTMLInputElement;
    fireEvent.change(xHashtags, { target: { value: "#news #viral" } });

    const newsletterCaption = document.getElementById("newsletter-caption") as HTMLTextAreaElement;
    expect(newsletterCaption).toBeTruthy();
    fireEvent.change(newsletterCaption, { target: { value: "In this week's issue: {clip_text}" } });

    // Save
    fireEvent.click(screen.getByRole("button", { name: /save campaign/i }));

    await waitFor(() => {
      expect(postedPayloads.length).toBe(1);
    });

    const payload = postedPayloads[0] as Record<string, unknown>;
    expect(payload.name).toBe("Multi-Platform Omni Campaign");
    expect(payload.platforms).toEqual(["x", "linkedin", "newsletter"]);
    expect(payload.platform_overrides).toEqual({
      x: {
        caption_structure: "Punchy short take: {clip_text}",
        hashtags: ["news", "viral"],
      },
      newsletter: {
        caption_structure: "In this week's issue: {clip_text}",
      },
    });
  });
});
