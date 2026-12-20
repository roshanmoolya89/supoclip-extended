export type Interval = { name: string; start: string; gap: number };
export type Preset = { name: string; zone: string; limit: number | null; intervals: Interval[] };
export type Plan = { preset: Preset; date: string; groups: string[][] };

export function presetError(p: Preset) {
  if (!p || typeof p.name !== "string" || !p.name.trim()) return "Name your preset.";
  if (typeof p.zone !== "string") return "Choose a time zone.";
  try {
    new Intl.DateTimeFormat("en", { timeZone: p.zone });
  } catch {
    return "Choose a valid time zone.";
  }
  if (!Array.isArray(p.intervals) || !p.intervals.length) return "Add an interval.";
  if (p.limit !== null && (!Number.isSafeInteger(p.limit) || p.limit < p.intervals.length))
    return "Daily limit must allow at least one video per interval.";
  for (const [i, slot] of p.intervals.entries()) {
    if (!slot || typeof slot.name !== "string" || !slot.name.trim()) return "Name every interval.";
    if (typeof slot.start !== "string" || !/^([01]\d|2[0-3]):[0-5]\d$/.test(slot.start))
      return "Choose a start time for each interval.";
    if (i && slot.start <= p.intervals[i - 1].start)
      return "Enter intervals in increasing time order.";
    if (!Number.isInteger(slot.gap) || slot.gap < 1 || slot.gap > 1440)
      return "Gaps must be 1 to 1440 whole minutes.";
  }
}

export function distribute(ids: string[], preset: Preset) {
  const count = preset.intervals.length;
  const days = Math.ceil(ids.length / (preset.limit || ids.length || 1));
  if (!count || ids.length < days * count || !Number.isFinite(days)) return [];
  const groups: string[][] = [];
  let offset = 0;
  for (let day = 0; day < days; day++) {
    const size = Math.ceil((ids.length - offset) / (days - day));
    for (let i = 0; i < count; i++) {
      const n = Math.floor(size / count) + Number(i < size % count);
      groups.push(ids.slice(offset, offset + n));
      offset += n;
    }
  }
  return groups;
}

export function dayAt(date: string, offset: number) {
  return new Date(Date.parse(date) + offset * 86400000).toISOString().slice(0, 10);
}

export function localDate(zone: string) {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: zone }).format(new Date());
}

function wallTime(formatter: Intl.DateTimeFormat, timestamp: number) {
  const parts = Object.fromEntries(
    formatter.formatToParts(timestamp).map((p) => [p.type, p.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

// Try offsets on both sides of a clock change. Reject skipped or repeated wall times.
function instant(wall: string, formatter: Intl.DateTimeFormat) {
  const target = Date.parse(wall + "Z");
  const matches = new Set<number>();
  for (const delta of [-86400000, 0, 86400000]) {
    const probe = target + delta;
    const local = wallTime(formatter, probe);
    const candidate = target + probe - Date.parse(local + "Z");
    if (wallTime(formatter, candidate) === wall) matches.add(candidate);
  }
  if (matches.size === 1) return new Date([...matches][0]).toISOString();
}

export function preview(plan: Plan, ids: string[], now = Date.now()) {
  const { preset, date, groups } = plan;
  const times = new Map<string, { iso: string; label: string }>();
  const fail = (error: string) => ({ times, error });
  const invalid = presetError(preset);
  if (invalid) return fail(invalid);
  if (!date || !Number.isFinite(Date.parse(date))) return fail("Choose a start date.");
  const n = preset.intervals.length;
  if (ids.length < n)
    return fail(
      `This preset has ${n} intervals. Select at least ${n} videos (${n - ids.length} more).`,
    );
  if (!groups.length || groups.length % n)
    return fail("Increase the daily limit or add videos to fill every interval.");
  const format = new Intl.DateTimeFormat("sv-SE", {
    timeZone: preset.zone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  for (const [i, group] of groups.entries()) {
    const slot = preset.intervals[i % n];
    const day = dayAt(date, Math.floor(i / n));
    if (!group.length) return fail("Every interval needs at least one video.");
    if (i % n === 0 && preset.limit && groups.slice(i, i + n).flat().length > preset.limit)
      return fail("Daily limit exceeded. Move a video to another day.");
    const [h, m] = slot.start.split(":").map(Number);
    for (const [j, id] of group.entries()) {
      const minutes = h * 60 + m + j * slot.gap;
      if (minutes >= 1440)
        return fail(`${slot.name} runs past midnight. Reduce its gap or move a video.`);
      const label = new Date(minutes * 60000).toISOString().slice(11, 16);
      if (label >= (preset.intervals[(i % n) + 1]?.start ?? "24:00"))
        return fail(`${slot.name} overlaps the next interval. Reduce its gap or move a video.`);
      const iso = instant(day + "T" + label, format);
      if (!iso) return fail(`Clock change at ${day} ${label}. Choose another time.`);
      if (Date.parse(iso) <= now + 30000)
        return fail("Choose a future start time and allow time for uploading.");
      times.set(id, { iso, label });
    }
  }
  if (
    times.size !== ids.length ||
    ids.some((id) => !times.has(id)) ||
    groups.flat().length !== ids.length
  )
    return fail("Selection changed. Reset distribution.");
  return { times, error: "" };
}
