import { triggerFileDownload } from "@/lib/clip-export";

export type ClipArchivePreflight = {
  filename: string;
  clipCount: number;
};

export function clipArchivePath(taskApiUrl: string, taskId: string): string {
  return `${taskApiUrl}/${encodeURIComponent(taskId)}/clips/zip`;
}

export function transcriptArchivePath(taskApiUrl: string, taskId: string): string {
  return `${taskApiUrl}/${encodeURIComponent(taskId)}/transcripts/zip`;
}

export type CampaignExportStructure = "nested" | "grouped" | "flat";

export function campaignArchivePath(
  taskApiUrl: string,
  taskId: string,
  options?: { structure?: CampaignExportStructure; folderName?: string },
): string {
  const base = `${taskApiUrl}/${encodeURIComponent(taskId)}/campaign-export/zip`;
  if (!options?.structure && !options?.folderName) return base;
  const params = new URLSearchParams();
  if (options.structure) params.set("structure", options.structure);
  if (options.folderName?.trim()) params.set("folder_name", options.folderName.trim());
  return `${base}?${params.toString()}`;
}

/**
 * Download every clip of a task as one ZIP.
 *
 * The archive is streamed by the backend, so the browser's own download
 * manager fetches it (no blob in memory). A preflight request runs the same
 * checks first (access, files present, no other ZIP download running), so
 * errors show up in the page instead of as a failed or JSON download.
 */
export async function downloadAllClips({
  taskApiUrl,
  taskId,
  readError,
  fallbackMessage,
  request = fetch,
  trigger = triggerFileDownload,
}: {
  taskApiUrl: string;
  taskId: string;
  readError: (response: Response) => Promise<string>;
  fallbackMessage: string;
  request?: typeof fetch;
  trigger?: (href: string, filename: string) => void;
}): Promise<ClipArchivePreflight> {
  const path = clipArchivePath(taskApiUrl, taskId);
  const response = await request(`${path}/preflight`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  const { filename, clip_count: clipCount } = (payload ?? {}) as { filename?: unknown; clip_count?: unknown };
  if (typeof filename !== "string" || !filename || typeof clipCount !== "number" || clipCount < 1) {
    throw new Error(fallbackMessage);
  }
  trigger(path, filename);
  return { filename, clipCount };
}

/** Download every available clip transcript in a named ZIP. */
export async function downloadAllTranscripts({
  taskApiUrl,
  taskId,
  readError,
  fallbackMessage,
  request = fetch,
  trigger = triggerFileDownload,
}: {
  taskApiUrl: string;
  taskId: string;
  readError: (response: Response) => Promise<string>;
  fallbackMessage: string;
  request?: typeof fetch;
  trigger?: (href: string, filename: string) => void;
}): Promise<ClipArchivePreflight> {
  const path = transcriptArchivePath(taskApiUrl, taskId);
  const response = await request(`${path}/preflight`, { cache: "no-store" });
  if (!response.ok) throw new Error(await readError(response));
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  const { filename, transcript_count: transcriptCount } = (payload ?? {}) as { filename?: unknown; transcript_count?: unknown };
  if (typeof filename !== "string" || !filename || typeof transcriptCount !== "number" || transcriptCount < 1) {
    throw new Error(fallbackMessage);
  }
  trigger(path, filename);
  return { filename, clipCount: transcriptCount };
}

/** Download every clip packaged with platform copy, metadata, and transcripts as one ZIP. */
export async function downloadCampaignArchive({
  taskApiUrl,
  taskId,
  structure,
  folderName,
  readError,
  fallbackMessage,
  request = fetch,
  trigger = triggerFileDownload,
}: {
  taskApiUrl: string;
  taskId: string;
  structure?: CampaignExportStructure;
  folderName?: string;
  readError: (response: Response) => Promise<string>;
  fallbackMessage: string;
  request?: typeof fetch;
  trigger?: (href: string, filename: string) => void;
}): Promise<ClipArchivePreflight & { hasCampaignContent?: boolean; totalBytes?: number }> {
  const base = `${taskApiUrl}/${encodeURIComponent(taskId)}/campaign-export/zip`;
  const params = new URLSearchParams();
  if (structure) params.set("structure", structure);
  if (folderName?.trim()) params.set("folder_name", folderName.trim());
  const qs = params.toString();
  const path = qs ? `${base}?${qs}` : base;
  const preflightUrl = qs ? `${base}/preflight?${qs}` : `${base}/preflight`;
  const response = await request(preflightUrl, { cache: "no-store" });
  if (!response.ok) throw new Error(await readError(response));
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  const {
    filename,
    clip_count: clipCount,
    has_campaign_content: hasCampaignContent,
    total_bytes: totalBytes,
  } = (payload ?? {}) as {
    filename?: unknown;
    clip_count?: unknown;
    has_campaign_content?: unknown;
    total_bytes?: unknown;
  };
  if (typeof filename !== "string" || !filename || typeof clipCount !== "number" || clipCount < 1) {
    throw new Error(fallbackMessage);
  }
  trigger(path, filename);
  return {
    filename,
    clipCount,
    hasCampaignContent: Boolean(hasCampaignContent),
    totalBytes: typeof totalBytes === "number" ? totalBytes : undefined,
  };
}
