export type SourceSelection =
  | { mode: "single_range"; range_start_seconds: number; range_end_seconds: number }
  | { mode: "split_full_source"; part_size_seconds: number };

export type SourceChoices = {
  source_duration_seconds: number;
  part_limit_seconds: number;
  part_size_options_seconds: number[];
  range_download_capability: "efficient" | "download_then_trim";
};

export type SourcePreflight = Omit<SourceChoices, "range_download_capability"> & {
  range_download_capability: SourceChoices["range_download_capability"] | "unsupported";
  requires_range: boolean;
  is_live?: true;
};

export function parseSourcePreflight(data: unknown): SourcePreflight | null {
  if (!data || typeof data !== "object") return null;
  const detail = data as Record<string, unknown>;
  const duration = detail.source_duration_seconds;
  const limit = detail.part_limit_seconds;
  const sizes = detail.part_size_options_seconds;
  const capability = detail.range_download_capability;
  if (typeof duration !== "number" || !Number.isSafeInteger(duration) || duration <= 0
    || typeof limit !== "number" || !Number.isSafeInteger(limit) || limit <= 0
    || !Array.isArray(sizes) || !sizes.every((value) => (value === 3600 || value === 5400) && value <= limit)
    || (capability !== "efficient" && capability !== "download_then_trim" && capability !== "unsupported")) return null;
  return {
    source_duration_seconds: duration,
    part_limit_seconds: limit,
    part_size_options_seconds: sizes,
    range_download_capability: capability,
    requires_range: duration > limit,
    ...(detail.is_live === true && { is_live: true as const }),
  };
}

export function sourceChoices(detail?: Record<string, unknown> | null): SourceChoices | null {
  const source = parseSourcePreflight(detail);
  if (!source) return null;
  const { requires_range, range_download_capability, ...choices } = source;
  return requires_range && range_download_capability !== "unsupported" ? { ...choices, range_download_capability } : null;
}

export function sourceClock(seconds: number): string {
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map((value) => String(value).padStart(2, "0")).join(":");
}

export function parseSourceClock(value: string): number | null {
  const time = /^(\d{1,4}):([0-5]\d):([0-5]\d)$/.exec(value.trim());
  return time ? Number(time[1]) * 3600 + Number(time[2]) * 60 + Number(time[3]) : null;
}
