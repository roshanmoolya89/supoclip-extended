import { describe, expect, it } from "vitest";
import { distribute, preview, type Preset } from "./upload-planner";

const preset: Preset = {
  name: "Daily",
  zone: "Asia/Kolkata",
  limit: null,
  intervals: ["08:00", "13:00", "20:00"].map((start) => ({ name: start, start, gap: 30 })),
};
function batch(size: number, p = preset, date = "2030-01-01") {
  const ids = Array.from({ length: size }, (_, i) => String(i));
  const groups = distribute(ids, p);
  return { groups, ...preview({ groups, preset: p, date }, ids, 0) };
}

describe("Upload Planner", () => {
  it("requires one per interval and distributes extras in order", () => {
    expect(batch(2).error).toContain("1 more");
    expect(batch(3).groups.map((g) => g.length)).toEqual([1, 1, 1]);
    expect(batch(4).groups).toEqual([["0", "1"], ["2"], ["3"]]);
    expect(batch(8).groups.map((g) => g.length)).toEqual([3, 3, 2]);
    expect(batch(8).times.get("1")?.iso).toBe("2030-01-01T03:00:00.000Z");
  });
  it("balances days without exceeding the cap", () => {
    const p = { ...preset, limit: 6 };
    expect(batch(30, p).groups.map((g) => g.length)).toEqual(Array(15).fill(2));
    expect(batch(7, p).groups.map((g) => g.length)).toEqual([2, 1, 1, 1, 1, 1]);
    expect(batch(4, { ...p, limit: 3 }).error).toContain("daily limit");
  });
  it("prevents overlaps, spillover and clock-change ambiguity", () => {
    expect(batch(34).error).toContain("overlaps");
    const single = (start: string) => ({
      ...preset,
      zone: "America/New_York",
      intervals: [{ start, name: "Night", gap: 30 }],
    });
    expect(batch(2, single("23:30")).error).toContain("midnight");
    expect(batch(1, single("02:30"), "2026-03-08").error).toContain("Clock");
    expect(batch(1, single("01:30"), "2026-11-01").error).toContain("Clock");
    expect(batch(1, single("00:00")).times.get("0")?.iso).toBe("2030-01-01T05:00:00.000Z");
  });
});
