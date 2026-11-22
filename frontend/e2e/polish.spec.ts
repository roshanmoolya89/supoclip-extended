import { expect, test } from "@playwright/test";

const generation = { id: "one", user_id: "user", source_title: "A conversation worth sharing", source_type: "youtube", status: "completed", clips_count: 1, created_at: "2026-09-16T10:00:00Z", updated_at: "2026-09-16T10:00:00Z" };
const clip = { id: "clip", filename: "clip.mp4", clip_order: 1, duration: 12, start_time: "00:10", end_time: "00:22", text: "A clear idea deserves a clear explanation.", video_url: "/tasks/one/clips/clip/file", relevance_score: 0.8, virality_score: 75 };
const sourcePreflight = (seconds: number) => ({
  source_duration_seconds: seconds, part_limit_seconds: 5400, part_size_options_seconds: [3600, 5400],
  range_download_capability: "efficient", requires_range: seconds > 5400,
});
const sourceLinkPlaceholder = "Paste a YouTube, Twitch, or Kick video link";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/auth/get-session**", (route) => route.fulfill({ json: { session: { id: "session", userId: "user", expiresAt: "2099-01-01T00:00:00Z" }, user: { id: "user", name: "Alex", email: "alex@example.com", emailVerified: true } } }));
  await page.route("**/api/fonts", (route) => route.fulfill({ json: { fonts: [] } }));
  await page.route("**/api/caption-templates", (route) => route.fulfill({ json: { templates: [{ id: "default", name: "Default", description: "Word captions" }] } }));
  await page.route("**/api/tasks/one", (route) => route.fulfill({ json: generation }));
  await page.route("**/api/tasks/one/clips", (route) => route.fulfill({ json: { clips: [clip] } }));
  await page.route("**/api/tasks/one/clips/clip/file**", (route) => route.fulfill({ status: 404 }));
  // Workflows stay off unless a test turns them on, so the classic composer is what these tests see.
  await page.route("**/api/tasks/workflows", (route) => route.fulfill({ json: { enabled: false, workflows: [], topic_max_chars: 120, instructions_max_chars: 500 } }));
  await page.route("**/api/tasks/source-preflight", (route) => route.fulfill({ json: sourcePreflight(600) }));
});

const workflowsInfo = {
  enabled: true,
  workflows: [
    { id: "highlights", available: true, min_source_seconds: 0 },
    { id: "series", available: true, min_source_seconds: 120, part_count: { min: 2, max: 10 }, lengths: { auto: [45, 150], short: [30, 60], medium: [45, 90], long: [90, 175] } },
    { id: "topic", available: true, min_source_seconds: 60 },
    { id: "recap", available: true, min_source_seconds: 180, lengths: { auto: null, short: 45, medium: 75, long: 120 } },
    { id: "trailer", available: true, min_source_seconds: 180, lengths: { auto: 30, short: 20, medium: 40, long: 60 } },
  ],
  topic_max_chars: 120,
  instructions_max_chars: 500,
};

test("full-frame framing can be selected and submitted on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
  await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
  await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
  await page.route("**/api/service-status/video-downloads", route => route.fulfill({ json: { component: { status: "operational" } } }));
  let submitted: Record<string, unknown> | undefined;
  await page.route("**/api/tasks/create", async route => {
    submitted = route.request().postDataJSON();
    await route.fulfill({ json: { task_id: "one" } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: /^Settings:/ }).click();
  await page.getByRole("tab", { name: /Framing/ }).click();
  const option = page.getByRole("radio", { name: /Full frame 9:16/ });
  await option.click();
  await expect(option).toHaveAttribute("aria-checked", "true");
  await page.screenshot({ path: "test-results/full-frame-framing-mobile.png" });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.keyboard.press("Escape");
  await page.getByPlaceholder(sourceLinkPlaceholder).fill("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
  await expect(page.getByText("Video duration 00:10:00")).toBeVisible();
  await page.getByRole("button", { name: "Generate clips", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks\/one$/);
  expect(submitted?.output_format).toBe("vertical_fit");
});

test("Twitch live link starts a two-minute capture", async ({ page }) => {
  await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
  await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
  await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
  await page.route("**/api/tasks/source-preflight", route => route.fulfill({ json: {
    ...sourcePreflight(120), is_live: true, part_size_options_seconds: [], range_download_capability: "unsupported",
  } }));
  let submitted: Record<string, unknown> | undefined;
  await page.route("**/api/tasks/create", async route => {
    submitted = route.request().postDataJSON();
    await route.fulfill({ json: { task_id: "one" } });
  });
  const url = "https://www.twitch.tv/demo_channel";
  await page.goto("/");
  await page.getByPlaceholder(sourceLinkPlaceholder).fill(url);
  await expect(page.getByText("Live stream · Records two minutes when processing starts")).toBeVisible();
  await page.screenshot({ path: "test-results/live-stream-capture.png" });
  await page.getByRole("button", { name: "Generate clips", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks\/one$/);
  expect(submitted?.source).toMatchObject({ url });
  expect(submitted?.source_processing).toBeUndefined();
});

test("long source composer opens an ordered batch on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
  await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
  await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
  await page.route("**/api/service-status/video-downloads", route => route.fulfill({ json: { component: { status: "operational" } } }));
  const batch = {
    batch_id: "test-batch", source_title: "Eight-hour demo recording", source_duration_seconds: 28800, progress: 18,
    status: "partially_failed", parts: Array.from({ length: 6 }, (_, part_index) => ({
      task_id: `demo-${part_index}`, part_index, start_seconds: part_index * 5400,
      end_seconds: Math.min((part_index + 1) * 5400, 28800), status: part_index === 0 ? "completed" : part_index === 1 ? "error" : "queued",
      progress: part_index === 0 ? 100 : 0,
      progress_message: part_index === 1 ? "Download timed out." : part_index === 2 ? "YouTube is rate limiting downloads. SupoClip will retry automatically." : null,
      youtube_retry_at: part_index === 2 ? "2026-11-21T15:30:00Z" : null,
    })),
  };
  let planning = true;
  await page.route("**/api/tasks/batches/test-batch", route => route.fulfill({ json: planning ? {
    ...batch,
    status: "processing",
    is_planning: true,
    waiting_for_gemini: true,
    parts: batch.parts.map((part) => ({ ...part, status: "queued", progress: 0 })),
  } : batch }));
  await page.route("**/api/tasks/source-preflight", route => route.fulfill({ json: sourcePreflight(28800) }));
  let creates = 0;
  await page.route("**/api/tasks/create", async route => {
    creates++;
    const body = route.request().postDataJSON();
    expect(route.request().headers()["idempotency-key"]).toBeTruthy();
    expect(body.source_processing).toEqual({ mode: "split_full_source", part_size_seconds: 5400 });
    await route.fulfill({ json: batch });
  });
  await page.goto("/");
  await page.getByPlaceholder(sourceLinkPlaceholder).fill("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
  await expect(page.getByText("Video duration 08:00:00")).toBeVisible();
  await expect(page.getByText("About 8 parts at 60 minutes per part")).toBeVisible();
  await expect(page.getByText("About 6 parts at 90 minutes per part")).toBeVisible();
  await page.screenshot({ path: "test-results/source-preflight-mobile.png" });
  await page.getByRole("button", { name: "Choose how to process" }).click();
  const dialog = page.getByRole("dialog", { name: "Choose what to process" });
  expect(creates).toBe(0);
  await dialog.getByRole("radio", { name: "Process the full video in parts" }).check();
  await expect(dialog.getByText("6 parts")).toBeVisible();
  await dialog.screenshot({ path: "test-results/long-source-composer.png" });
  expect(await dialog.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true);
  await dialog.getByRole("button", { name: "Start processing" }).click();
  await expect(page).toHaveURL(/\/tasks\/batches\/test-batch$/);
  await expect(page.getByRole("status").filter({ hasText: "Waiting for Gemini analysis" })).toBeVisible();
  await page.screenshot({ path: "test-results/gemini-batch-wait.png", fullPage: true });
  planning = false;
  await expect(page.getByRole("heading", { name: batch.source_title })).toBeVisible();
  await expect(page.getByText("07:30:00 – 08:00:00")).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry part" })).toBeVisible();
  await expect(page.getByText("YouTube is rate limiting downloads. SupoClip will retry automatically.")).toBeVisible();
  await page.screenshot({ path: "test-results/long-source-batch.png", fullPage: true });
});

test("a completed source part with no clips links to the rest of the batch", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
  await page.route("**/api/tasks/one", route => route.fulfill({
    json: { ...generation, batch_id: "test-batch", part_index: 1, clips_count: 0 },
  }));
  await page.route("**/api/tasks/one/clips", route => route.fulfill({ json: { clips: [] } }));
  await page.route("**/api/tasks/batches/test-batch", route => route.fulfill({
    json: {
      source_title: "Demo recording", source_duration_seconds: 7200, status: "partially_failed", progress: 50,
      parts: [
        { task_id: "failed-part", part_index: 0, start_seconds: 0, end_seconds: 3600, status: "error", progress: 0, progress_message: "Could not download the selected highlights." },
        { task_id: "one", part_index: 1, start_seconds: 3600, end_seconds: 7200, status: "completed", progress: 100 },
      ],
    },
  }));

  await page.goto("/tasks/one");
  await expect(page.getByRole("heading", { name: "No clips in this part" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "No Clips Generated", exact: true })).toHaveCount(0);
  await page.screenshot({ path: "test-results/source-batch-empty-part.png", fullPage: true });
  await page.getByRole("link", { name: "Back to source batch" }).last().click();

  await expect(page).toHaveURL(/\/tasks\/batches\/test-batch$/);
  await expect(page.getByText("Could not download the selected highlights.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry part" })).toBeVisible();
});

test("regenerate a finished source part and open the new generation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
  await page.route("**/api/tasks/batches/test-batch", route => route.fulfill({ json: {
    source_title: "Demo recording", source_duration_seconds: 7200, status: "processing", progress: 50,
    parts: [
      { task_id: "active-part", part_index: 0, start_seconds: 0, end_seconds: 3600, status: "queued", progress: 0 },
      { task_id: "finished-part", part_index: 1, start_seconds: 3600, end_seconds: 7200, status: "completed", progress: 100 },
    ],
  } }));
  const keys: string[] = [];
  await page.route("**/api/tasks/batches/test-batch/regenerate", route => {
    expect(route.request().postDataJSON()).toEqual({ task_id: "finished-part" });
    keys.push(route.request().headers()["idempotency-key"]);
    return keys.length === 1
      ? route.fulfill({ status: 503, json: { detail: "Please try again" } })
      : route.fulfill({ json: { task_id: "one", batch_id: "new-batch" } });
  });

  await page.goto("/tasks/batches/test-batch");
  await expect(page.getByRole("button", { name: "Regenerate part", exact: true })).toHaveCount(1);
  await page.getByRole("button", { name: "Regenerate part", exact: true }).click();
  const confirmation = page.getByRole("alertdialog", { name: "Regenerate part 2?" });
  await expect(confirmation).toContainText("01:00:00–02:00:00");
  await expect(confirmation).toContainText("Your existing clips stay available.");
  await confirmation.screenshot({ path: "test-results/regenerate-source-part.png" });
  await confirmation.getByRole("button", { name: "Regenerate part", exact: true }).click();
  await expect(confirmation.getByRole("alert")).toHaveText("Please try again");
  await confirmation.getByRole("button", { name: "Regenerate part", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks\/one$/);
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
});

test("paste and blur check the latest link and temporary failures can be retried", async ({ page }) => {
  const firstUrl = "https://www.twitch.tv/videos/100654321";
  const secondUrl = "https://www.twitch.tv/videos/100654322";
  const unavailableUrl = "https://www.twitch.tv/videos/100654323";
  let releaseFirst = () => {};
  const firstResponse = new Promise<void>((resolve) => { releaseFirst = resolve; });
  let secondAttempts = 0;
  await page.route("**/api/tasks/source-preflight", async (route) => {
    const { url } = route.request().postDataJSON();
    if (url === firstUrl) {
      await firstResponse;
      await route.fulfill({ json: sourcePreflight(28800) }).catch(() => {});
      return;
    }
    if (url === unavailableUrl) {
      await route.fulfill({ status: 422, json: { detail: { code: "VIDEO_UNAVAILABLE", message: "This video is private." } } });
      return;
    }
    expect(url).toBe(secondUrl);
    if (++secondAttempts === 1) {
      await route.fulfill({ status: 503, json: { detail: { code: "VIDEO_METADATA_TIMEOUT", message: "The provider took too long to answer." } } });
      return;
    }
    await route.fulfill({ json: sourcePreflight(900) });
  });
  await page.goto("/");
  const link = page.getByPlaceholder(sourceLinkPlaceholder);
  await link.evaluate((input: HTMLInputElement, value) => {
    input.dispatchEvent(new ClipboardEvent("paste", { bubbles: true }));
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }, firstUrl);
  await expect(page.getByText("Checking video duration…")).toBeVisible();
  await link.fill(secondUrl);
  await link.blur();
  await expect(page.getByText("The provider took too long to answer.")).toBeVisible();
  releaseFirst();
  await page.getByRole("button", { name: "Retry check" }).click();
  await expect(page.getByText("Video duration 00:15:00")).toBeVisible();
  await expect(page.getByText("Video duration 08:00:00")).toHaveCount(0);
  await link.clear();
  await expect(page.getByText("Video duration 00:15:00")).toHaveCount(0);
  await link.fill(unavailableUrl);
  await expect(page.getByText("This video is private.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry check" })).toHaveCount(0);
});

test("an uploaded source shows a local estimate and reuses the upload on confirmation", async ({ page }) => {
  const videoUrl = "upload://demo-video";
  await page.route("**/api/upload/authorization", route => route.fulfill({ json: { directUpload: false, reason: "signed_backend_auth_required" } }));
  let uploads = 0;
  await page.route("**/api/upload", route => {
    uploads++;
    return route.fulfill({ json: { video_path: videoUrl } });
  });
  let submittedRange: unknown;
  await page.route("**/api/tasks/create", route => {
    const body = route.request().postDataJSON();
    expect(body.source.url).toBe(videoUrl);
    if (!body.source_processing) {
      return route.fulfill({ status: 422, json: { detail: { ...sourcePreflight(7200), code: "SOURCE_RANGE_REQUIRED" } } });
    }
    submittedRange = body.source_processing;
    return route.fulfill({ status: 503, json: { detail: "Try again." } });
  });
  await page.goto("/");
  await page.locator("#video-upload").setInputFiles("public/clips/podcast-1.mp4");
  await expect(page.getByText(/^Estimated duration 00:/)).toBeVisible();
  await expect.poll(() => uploads).toBe(0);
  await page.getByRole("button", { name: "Generate clips", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Choose what to process" });
  await expect(dialog.getByText(/This video is 02:00:00/)).toBeVisible();
  await dialog.getByRole("button", { name: "Back", exact: true }).click();
  await expect(page.getByText("Video duration 02:00:00")).toBeVisible();
  await page.getByRole("button", { name: "Choose how to process" }).click();
  await dialog.getByRole("button", { name: "Start processing" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Try again.");
  expect(submittedRange).toEqual({ mode: "single_range", range_start_seconds: 0, range_end_seconds: 5400 });
  expect(uploads).toBe(1);
});


test("a duplicate submission opens the generation already in progress", async ({ page }) => {
  await page.route("**/api/tasks/one", route => route.fulfill({ json: { ...generation, status: "processing", clips_count: 0 } }));
  await page.route("**/api/tasks/one/clips", route => route.fulfill({ json: { clips: [] } }));
  await page.route("**/api/tasks/one/progress", route => route.fulfill({ status: 503 }));
  await page.goto("/tasks/one?already=1");
  await expect(page.getByText("This video is already being processed.")).toBeVisible();
  await page.screenshot({ path: "test-results/already-processing.png" });
  await page.goto("/tasks/one");
  await expect(page.getByText("This video is already being processed.")).toHaveCount(0);
});

test("results send editing to the selected clip and expose one status badge", async ({ page }) => {
  await page.goto("/tasks/one");
  await expect(page.getByRole("heading", { name: generation.source_title })).toBeVisible();
  await expect(page.getByText("Completed", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Edit", exact: true })).toHaveAttribute("href", "/tasks/one/edit?clip=clip");
  await expect(page.getByPlaceholder("Start trim (sec)")).toHaveCount(0);
  await page.screenshot({ path: "test-results/results-polish.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("clip cards show Published after a social upload finishes", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/tasks/one", route => route.fulfill({ json: { ...generation, clips_count: 3 } }));
  await page.route("**/api/tasks/one/clips", route => route.fulfill({ json: { clips: [
    { ...clip, hook_title: "Already published" },
    { ...clip, id: "second", clip_order: 2, hook_title: "Publishing now", virality_score: 70 },
    { ...clip, id: "third", clip_order: 3, hook_title: "Scheduled for later", virality_score: 65 },
  ] } }));
  await page.route("**/api/social/providers", route => route.fulfill({ json: { providers: [] } }));
  await page.route("**/api/social/connections", route => route.fulfill({ json: { connections: [] } }));
  let finished = false;
  await page.route("**/api/social/posts?task_id=one", route => route.fulfill({ json: { posts: [
    { id: "post-2", clip_id: "second", provider: "youtube", status: finished ? "published" : "publishing", privacy_level: "public" },
    { id: "post-3", clip_id: "third", provider: "youtube", status: "scheduled", privacy_level: "public" },
  ], published_clip_ids: finished ? [clip.id, "second"] : [clip.id] } }));
  await page.goto("/tasks/one");

  const articles = page.getByRole("article");
  const badge = (title: string) => articles
    .filter({ has: page.getByRole("heading", { name: title, exact: true }) })
    .getByText("Published", { exact: true });
  await expect(badge("Already published")).toBeVisible();
  await expect(badge("Publishing now")).toHaveCount(0);
  await expect(badge("Scheduled for later")).toHaveCount(0);

  finished = true;
  await expect(badge("Publishing now")).toBeVisible({ timeout: 10_000 });
  await expect(badge("Scheduled for later")).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: "test-results/published-clip-cards.png", fullPage: true });
});

test("generation list refreshes active jobs without losing selection", async ({ page }) => {
  let reads = 0;
  await page.route(/\/api\/tasks\/?$/, (route) => route.fulfill({ json: { tasks: [{ ...generation, status: ++reads === 1 ? "processing" : "completed" }] } }));
  await page.goto("/list");
  await expect(page.getByText("Processing", { exact: true })).toBeVisible();
  await page.getByRole("checkbox").last().check();
  await expect(page.getByText("Completed", { exact: true })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole("checkbox").last()).toBeChecked();
});




test("task completion retries a transient clip-read failure", async ({ page }) => {
  let taskReads = 0;
  let clipReads = 0;
  await page.route("**/api/tasks/one", route => route.fulfill({ json: { ...generation, status: ++taskReads === 1 ? "processing" : "completed" } }));
  await page.route("**/api/tasks/one/clips", route => {
    clipReads++;
    if (clipReads === 2) return route.fulfill({ status: 503, json: { detail: "Temporary clip lookup failure" } });
    return route.fulfill({ json: { clips: clipReads === 1 ? [] : [clip] } });
  });
  await page.route("**/api/tasks/one/progress", route => route.fulfill({ status: 503 }));
  await page.goto("/tasks/one");
  await expect(page.getByText("Completed", { exact: true })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("link", { name: "Edit", exact: true })).toHaveAttribute("href", "/tasks/one/edit?clip=clip");
  expect(taskReads).toBeGreaterThanOrEqual(3);
  expect(clipReads).toBeGreaterThanOrEqual(3);
  await expect(page.getByRole("heading", { name: "Something went wrong" })).toHaveCount(0);
});


test("signed-out settings displays the sign-in gate without loading preferences", async ({ page }) => {
  let preferenceReads = 0;
  await page.route("**/api/auth/get-session**", route => route.fulfill({ json: null }));
  await page.route("**/api/preferences", route => {
    preferenceReads++;
    return route.fulfill({ status: 401, json: { error: "Unauthorized" } });
  });
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Sign In Required" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign In", exact: true })).toHaveAttribute("href", "/sign-in");
  await expect(page.getByRole("button", { name: /save preferences/i })).toHaveCount(0);
  expect(preferenceReads).toBe(0);
});

test("signed-in settings waits for preferences before showing the form", async ({ page }) => {
  let finish!: () => void;
  let started!: () => void;
  const pending = new Promise<void>(resolve => finish = resolve);
  const loading = new Promise<void>(resolve => started = resolve);
  await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
  await page.route("**/api/preferences", async route => {
    started();
    await pending;
    await route.fulfill({ json: { fontFamily: "TikTokSans-Regular", fontSize: 24, fontColor: "#FFFFFF", notifyOnCompletion: true } });
  });
  await page.goto("/settings");
  await loading;
  await expect(page.getByRole("button", { name: /save preferences/i })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Sign In Required" })).toHaveCount(0);
  finish();
  await expect(page.getByRole("heading", { name: "Caption defaults" })).toBeVisible();
  // Nothing to save until a preference changes.
  await expect(page.getByRole("button", { name: /save preferences/i })).toHaveCount(0);
  await page.getByRole("switch").first().click();
  await expect(page.getByRole("button", { name: /save preferences/i })).toBeVisible();
});

test("self-hosted settings credits the original SupoClip project", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
  await page.route("**/api/preferences", route => route.fulfill({
    json: { fontFamily: "TikTokSans-Regular", fontSize: 24, fontColor: "#FFFFFF", notifyOnCompletion: true },
  }));

  await page.goto("/settings");
  const about = page.locator("section").filter({ has: page.getByRole("heading", { name: "About", exact: true }) });
  await expect(about.getByText("Based on SupoClip.")).toBeVisible();
  await expect(about.getByRole("link", { name: "Original repository" })).toHaveAttribute("href", "https://github.com/FujiwaraChoki/supoclip");
  await expect(about.getByRole("link", { name: "supoclip.com" })).toHaveAttribute("href", "https://www.supoclip.com");
  await about.screenshot({ path: testInfo.outputPath("settings-about.png") });
});

test("font info stays open in a real selector and preserves the selected font", async ({ page }) => {
  await page.route("**/api/fonts", route => route.fulfill({ json: { fonts: [
    { name: "TikTokSans-Regular", display_name: "TikTok Sans Regular", scope: "system", supported_languages: ["en", "pt", "es", "fr", "de", "it", "pl", "tr", "vi", "el", "ru", "uk", "af"] },
    { name: "custom", display_name: "Custom Font", scope: "user", supported_languages: ["hi"] },
  ] } }));
  await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
  await page.route("**/api/preferences", route => route.fulfill({ json: { fontFamily: "TikTokSans-Regular", fontSize: 24, fontColor: "#FFFFFF", notifyOnCompletion: true } }));
  await page.goto("/settings");
  await expect(page.getByRole("combobox", { name: "Language", exact: true })).toBeVisible();
  const selector = page.getByRole("combobox", { name: "Font", exact: true });
  await selector.click();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("button", { name: "Language support for TikTok Sans Regular" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "TikTok Sans Regular: language support" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("option", { name: "TikTok Sans Regular", exact: true })).toHaveAttribute("data-state", "checked");
  await page.getByRole("button", { name: "Language support for Custom Font" }).click();
  await expect(page.getByRole("heading", { name: "Custom Font: language support" })).toBeVisible();
  await expect(page.getByText(/^Supported:\s*Hindi$/)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("heading", { name: "Custom Font: language support" })).toHaveCount(0);
  await expect(page.getByRole("listbox")).toBeVisible();
  await page.getByRole("option", { name: "Custom Font", exact: true }).click();
  await expect(selector).toHaveText("Custom Font");
  await expect(page.getByRole("button", { name: /save preferences/i })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await selector.click();
  await page.getByRole("button", { name: "Language support for TikTok Sans Regular" }).click();
  await expect(page.getByRole("heading", { name: "TikTok Sans Regular: language support" })).toBeVisible();
  await page.screenshot({ path: "test-results/font-language-info.png" });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

for (const path of ["/", "/tasks/one"]) {
  test(`font info works inside caption controls at ${path}`, async ({ page }) => {
    await page.route("**/api/fonts", route => route.fulfill({ json: { fonts: [
      { name: "Inter", display_name: "Inter", scope: "system", supported_languages: ["en", "pt"] },
    ] } }));
    await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
    await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
    await page.goto(path);
    if (path === "/") {
      await page.getByRole("button", { name: /^Settings:/ }).click();
      await page.getByRole("tab", { name: /Captions/ }).click();
    } else {
      await page.getByRole("button", { name: "More actions", exact: true }).click();
      await page.getByRole("menuitem", { name: "Restyle", exact: true }).click();
    }
    await page.getByRole("combobox").first().click();
    await page.getByRole("button", { name: "Language support for Inter" }).click();
    await expect(page.getByRole("heading", { name: "Inter: language support" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("listbox")).toBeVisible();
    await page.getByRole("option", { name: "Inter", exact: true }).click();
    await expect(page.getByRole("combobox").first()).toHaveText("Inter");
  });
}


test("signed-out pages hydrate consistently after the shared session resolves", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/api/auth/get-session**", route => route.fulfill({ json: null }));
  for (const path of ["/list", "/settings", "/settings/api-keys"]) {
    await page.goto(path);
    await expect(page.getByRole("link", { name: "Sign In", exact: true })).toBeVisible();
  }
  expect(errors).toEqual([]);
});


test("API keys require verification while existing keys remain manageable", async ({ page }) => {
  let verified = false;
  let created = false;
  await page.route("**/api/auth/get-session**", route => route.fulfill({ json: {
    session: { id: "session", userId: "user", expiresAt: "2099-01-01T00:00:00Z" },
    user: { id: "user", name: "Alex", email: "alex@example.com", emailVerified: verified },
  } }));
  await page.route("**/api/api-keys", route => {
    if (route.request().method() === "POST") {
      created = true;
      return route.fulfill({ json: { api_key: { id: "new", key: "sk_once-only" } } });
    }
    return route.fulfill({ json: { api_keys: [{ id: "old", name: "Existing integration", key_prefix: "sk_existing", revoked: false, created_at: null, last_used_at: null }] } });
  });
  await page.route("**/api/auth/send-verification-email", route => route.fulfill({ json: { status: true } }));
  await page.goto("/settings/api-keys");
  const createKey = page.getByRole("button", { name: "Create key", exact: true });
  await expect(createKey).toBeDisabled();
  await expect(page.getByRole("button", { name: "Revoke", exact: true })).toBeEnabled();
  await page.screenshot({ path: "test-results/api-keys-verification-desktop.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("button", { name: "Send verification email" })).toBeVisible();
  await page.screenshot({ path: "test-results/api-keys-verification-mobile.png", fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Send verification email" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Verification email requested" })).toBeVisible();
  expect(created).toBe(false);
  verified = true;
  await page.getByRole("button", { name: "I have verified my email" }).click();
  await expect(createKey).toBeEnabled();
  await createKey.click();
  await page.getByRole("dialog").getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.getByText("sk_once-only", { exact: true })).toBeVisible();
  expect(created).toBe(true);
});

for (const width of [390, 1280]) {
  test(`clip length is remembered and sent with generation at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
    await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
    await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
    await page.route("**/api/service-status/video-downloads", route => route.fulfill({ json: { component: { status: "operational" } } }));
    let preference = "medium";
    await page.route("**/api/preferences", async route => {
      if (route.request().method() === "PATCH") preference = route.request().postDataJSON().clipLength;
      await route.fulfill({ json: { clipLength: preference } });
    });
    let submitted: Record<string, unknown> | undefined;
    await page.route("**/api/tasks/create", async route => {
      submitted = route.request().postDataJSON();
      await route.fulfill({ json: { task_id: "one" } });
    });
    await page.goto("/");
    const picker = page.getByRole("button", { name: /^Settings:/ });
    await expect(picker).toContainText("Medium (30–60s)");
    await picker.click();
    await page.getByRole("tab", { name: /^Clip length\b/ }).click();
    await page.getByRole("radio", { name: "Long (1–2 min)", exact: true }).click();
    await expect(page.getByRole("radio", { name: "Long (1–2 min)", exact: true })).toHaveAttribute("aria-checked", "true");
    await expect.poll(() => preference).toBe("long");
    await page.screenshot({ path: `test-results/clip-length-${width}.png` });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.keyboard.press("Escape");
    await page.reload();
    await expect(picker).toContainText("Long (1–2 min)");
    await page.getByPlaceholder("Paste a YouTube, Twitch, or Kick video link").fill("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
    await page.getByRole("button", { name: "Generate clips", exact: true }).click();
    await expect(page).toHaveURL(/\/tasks\/one$/);
    expect(submitted?.clip_length).toBe("long");
  });
}

for (const clipLength of ["auto", "long"]) {
  test(`composer fits one row at every width with ${clipLength} clip length`, async ({ page }) => {
    await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
    await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
    await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
    await page.route("**/api/service-status/video-downloads", route => route.fulfill({ json: { component: { status: "operational" } } }));
    await page.route("**/api/preferences", route => route.fulfill({ json: { clipLength } }));
    // Widest composer: the server offers B-roll and it is switched on.
    await page.route("**/api/broll/status", route => route.fulfill({ json: { configured: true, provider: "pexels" } }));
    await page.goto("/");
    await page.getByRole("button", { name: /^Settings:/ }).click();
    await page.getByRole("tab", { name: /B-roll/ }).click();
    await page.getByRole("switch", { name: "B-roll" }).click();
    await page.keyboard.press("Escape");
    const submit = page.getByRole("button", { name: "Generate clips", exact: true });
    const upload = page.getByRole("button", { name: "Upload a video file", exact: true });
    await expect(page.getByRole("button", { name: /^Settings:/ })).toContainText(clipLength === "auto" ? "Auto length" : "Long (1–2 min)");
    for (const width of [320, 390, 768, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      for (const url of ["", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"]) {
        await page.getByLabel("YouTube, Twitch, or Kick URL", { exact: true }).fill(url);
        const buttonBox = await submit.boundingBox();
        const uploadBox = await upload.boundingBox();
        expect(buttonBox).not.toBeNull();
        expect(uploadBox).not.toBeNull();
        const settingsBox = await page.getByRole("button", { name: /^Settings:/ }).boundingBox();
        expect(Math.abs(buttonBox!.y - uploadBox!.y)).toBeLessThanOrEqual(4);
        expect(Math.abs(settingsBox!.y - uploadBox!.y)).toBeLessThanOrEqual(4);
        expect(buttonBox!.x).toBeGreaterThan(settingsBox!.x + settingsBox!.width);
        await expect(submit).toBeVisible();
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      }
      if (width === 390 || width === 1280) {
        await page.screenshot({ path: `test-results/submit-layout-${clipLength}-${width}.png`, fullPage: true });
      }
    }
  });
}

test("captions turn off from the caption style menu and the composer stays on one row", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
  await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
  await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
  await page.route("**/api/service-status/video-downloads", route => route.fulfill({ json: { component: { status: "operational" } } }));
  await page.route("**/api/preferences", route => route.fulfill({ json: { clipLength: "long" } }));
  let submitted: Record<string, unknown> | undefined;
  await page.route("**/api/tasks/create", async route => {
    submitted = route.request().postDataJSON();
    await route.fulfill({ json: { task_id: "one" } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: /^Settings:/ }).click();
  await page.getByRole("tab", { name: /Captions/ }).click();
  await page.getByRole("switch", { name: "Captions", exact: true }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: /^Settings:/ })).toContainText("No captions");
  await page.getByLabel("YouTube, Twitch, or Kick URL", { exact: true }).fill("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
  const submit = page.getByRole("button", { name: "Generate clips", exact: true });
  const uploadBox = await page.getByRole("button", { name: "Upload a video file", exact: true }).boundingBox();
  expect(Math.abs((await submit.boundingBox())!.y - uploadBox!.y)).toBeLessThanOrEqual(4);
  await submit.click();
  await expect(page).toHaveURL(/\/tasks\/one$/);
  expect(submitted?.add_subtitles).toBe(false);
});

for (const width of [390, 1280]) {
  test(`workflow picker sends a series and a topic search at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.route("**/api/tasks/workflows", route => route.fulfill({ json: workflowsInfo }));
    await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
    await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
    await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
    await page.route("**/api/service-status/video-downloads", route => route.fulfill({ json: { component: { status: "operational" } } }));
    await page.route("**/api/broll/status", route => route.fulfill({ json: { configured: true, provider: "pexels" } }));
    let preferenceSaved = false;
    await page.route("**/api/preferences", async route => {
      // The saved clip length stays out of it; remembered create settings are separate.
      if (route.request().method() === "PATCH" && route.request().postDataJSON()?.clipLength !== undefined) preferenceSaved = true;
      await route.fulfill({ json: { clipLength: "medium" } });
    });
    const submitted: Record<string, unknown>[] = [];
    await page.route("**/api/tasks/create", async route => {
      submitted.push(route.request().postDataJSON());
      await route.fulfill({ json: { task_id: "one" } });
    });

    await page.goto("/");
    const picker = page.getByRole("radiogroup", { name: "What do you want to make?" });
    await expect(picker).toBeVisible();
    await page.getByRole("button", { name: /^Settings:/ }).click();
    await page.getByRole("tab", { name: /B-roll/ }).click();
    await page.getByRole("switch", { name: "B-roll" }).click();
    await page.keyboard.press("Escape");
    await page.getByLabel("YouTube, Twitch, or Kick URL", { exact: true }).fill("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
    const submitBox = await page.getByRole("button", { name: "Generate clips", exact: true }).boundingBox();
    const uploadBox = await page.getByRole("button", { name: "Upload a video file", exact: true }).boundingBox();
    // Highlights keeps the one-row desktop composer with the instructions chip added.
    if (width >= 1280) expect(Math.abs(submitBox!.y - uploadBox!.y)).toBeLessThanOrEqual(4);
    await page.getByRole("radio", { name: /Series/ }).click();
    await page.getByRole("button", { name: /^Settings:/ }).click();
    await page.getByRole("tab", { name: /Number of parts/ }).click();
    await page.getByRole("radio", { name: "4 parts", exact: true }).click();
    await page.getByRole("tab", { name: /Part length/ }).click();
    await page.getByRole("radio", { name: "Short (30–60s)", exact: true }).click();
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Instructions", exact: true }).click();
    await page.getByRole("textbox", { name: "Instructions", exact: true }).fill("Focus on the story about the first startup");
    await page.getByLabel("YouTube, Twitch, or Kick URL", { exact: true }).fill("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: `test-results/workflow-series-${width}.png`, fullPage: true });
    await page.getByRole("button", { name: "Generate series", exact: true }).click();
    await expect(page).toHaveURL(/\/tasks\/one$/);
    expect(submitted[0]?.workflow).toBe("series");
    expect(submitted[0]?.workflow_options).toEqual({ part_count: 4 });
    expect(submitted[0]?.instructions).toBe("Focus on the story about the first startup");
    expect(submitted[0]?.clip_length).toBe("short");
    expect(preferenceSaved).toBe(false);

    await page.goto("/?workflow=topic");
    await expect(page.getByRole("radio", { name: /Topic/ })).toHaveAttribute("aria-checked", "true");
    await expect(page).toHaveURL(/\/$/);
    await page.getByLabel("YouTube, Twitch, or Kick URL", { exact: true }).fill("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
    await expect(page.getByRole("button", { name: "Find moments", exact: true })).toBeDisabled();
    await page.getByLabel("Topic", { exact: true }).fill("building a business");
    await page.screenshot({ path: `test-results/workflow-topic-${width}.png`, fullPage: true });
    await page.getByRole("button", { name: "Find moments", exact: true }).click();
    await expect(page).toHaveURL(/\/tasks\/one$/);
    expect(submitted[1]?.workflow).toBe("topic");
    expect(submitted[1]?.workflow_options).toEqual({ topic: "building a business" });
    expect(submitted[1]?.clip_length).toBe("medium");
  });
}

test("a request pasted with the link becomes instructions and suggests the matching workflow", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.route("**/api/tasks/workflows", route => route.fulfill({ json: workflowsInfo }));
  await page.route("**/api/tasks/billing-summary", route => route.fulfill({ json: { monetization_enabled: false } }));
  await page.route(/\/api\/tasks\/?(\?.*)?$/, route => route.fulfill({ json: { tasks: [] } }));
  await page.route("**/api/announcements**", route => route.fulfill({ json: { announcements: [] } }));
  await page.route("**/api/service-status/video-downloads", route => route.fulfill({ json: { component: { status: "operational" } } }));
  let submitted: Record<string, unknown> | undefined;
  await page.route("**/api/tasks/create", async route => {
    submitted = route.request().postDataJSON();
    await route.fulfill({ json: { task_id: "one" } });
  });
  await page.goto("/");
  const url = page.getByLabel("YouTube, Twitch, or Kick URL", { exact: true });
  await url.fill("https://www.youtube.com/watch?v=dQw4w9WgXcQ make a short recap of the money advice");
  await url.blur();
  await expect(url).toHaveValue("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
  await expect(page.getByRole("textbox", { name: "Instructions", exact: true })).toHaveValue("make a short recap of the money advice");
  await expect(page.getByRole("radio", { name: /Highlights/ })).toHaveAttribute("aria-checked", "true");
  await page.screenshot({ path: "test-results/workflow-url-rescue.png" });
  await page.getByRole("button", { name: "Make a recap instead?", exact: true }).click();
  await expect(page.getByRole("radio", { name: /Recap/ })).toHaveAttribute("aria-checked", "true");
  await page.getByRole("button", { name: "Make recap", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks\/one$/);
  expect(submitted?.workflow).toBe("recap");
  expect(submitted?.workflow_options).toBeUndefined();
  expect(submitted?.instructions).toBe("make a short recap of the money advice");
});
