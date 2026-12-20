"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { UploadIntervals, usePresets } from "@/components/upload-intervals";
import { type Preset, presetError } from "@/lib/upload-planner";

export default function UploadPlannerSettings() {
  const { presets, setPresets, failed } = usePresets();
  const [draft, setDraft] = useState<Preset>();
  const [index, setIndex] = useState(-1);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  function edit(preset: Preset, i = -1) {
    setMessage("");
    setDraft(preset);
    setIndex(i);
  }
  async function save(next: Preset[]) {
    if (new Set(next.map((p) => p.name.trim().toLowerCase())).size !== next.length)
      return setMessage("Choose a unique preset name.");
    setBusy(true);
    try {
      const res = await fetch("/api/upload-presets", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(next),
      });
      if (!res.ok) throw Error();
      setPresets(next);
      setDraft(undefined);
      setMessage("Changes saved.");
    } catch {
      setMessage("Could not save presets. Please retry.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="mx-auto max-w-3xl space-y-5 px-5 py-10">
      <Link href="/settings" className="text-sm text-muted-foreground">
        ← Settings
      </Link>
      <h1 className="text-2xl font-semibold">Upload Planner</h1>
      <p className="text-sm text-muted-foreground">
        Create reusable schedules for YouTube batches. Each interval gets at least one video, with
        extra videos going to earlier intervals first.
      </p>
      {!presets ? (
        <p>{failed ? "Could not load presets." : "Loading…"}</p>
      ) : (
        <fieldset disabled={busy} className="space-y-4">
          {!draft ? (
            <>
              {presets.map((p, i) => (
                <article key={p.name} className="space-y-3 rounded-xl border p-5">
                  <h2 className="font-semibold">
                    {p.name} · {p.zone}
                  </h2>
                  <p className="text-sm">
                    {p.intervals.map((s) => s.name + " " + s.start).join(" · ")} ·{" "}
                    {p.limit ? p.limit + " per day max" : "Single day"}
                  </p>
                  <Button variant="outline" onClick={() => edit(p, i)}>
                    Edit
                  </Button>
                  <Button variant="ghost" onClick={() => edit({ ...p, name: p.name + " copy" })}>
                    Duplicate
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      if (confirm("Delete this preset?"))
                        void save(presets.filter((_, j) => j !== i));
                    }}
                  >
                    Delete
                  </Button>
                </article>
              ))}
              <Button
                onClick={() =>
                  edit({
                    name: "",
                    zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                    limit: null,
                    intervals: ["Morning", "Afternoon", "Night"].map((name, i) => ({
                      name,
                      start: ["08:00", "13:00", "20:00"][i],
                      gap: 30,
                    })),
                  })
                }
              >
                New preset
              </Button>
            </>
          ) : (
            <div className="space-y-5 rounded-xl border p-5 text-sm">
              <label className="block">
                Preset name
                <Input
                  value={draft.name}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                />
              </label>
              <label className="block">
                Time zone
                <Input
                  list="zones"
                  value={draft.zone}
                  onChange={(e) => setDraft({ ...draft, zone: e.target.value })}
                />
              </label>
              <datalist id="zones">
                {["UTC", ...Intl.supportedValuesOf("timeZone")].map((z) => (
                  <option key={z}>{z}</option>
                ))}
              </datalist>
              <label className="block">
                Maximum videos per day
                <Input
                  type="number"
                  min={1}
                  placeholder="No limit · single day"
                  value={draft.limit ?? ""}
                  onChange={(e) =>
                    setDraft({ ...draft, limit: e.target.value ? Number(e.target.value) : null })
                  }
                />
              </label>
              <UploadIntervals preset={draft} change={setDraft} editing />
              <Button
                onClick={() => {
                  const error = presetError(draft);
                  if (error) return setMessage(error);
                  void save(
                    index < 0
                      ? [...presets, draft]
                      : presets.map((p, i) => (index === i ? draft : p)),
                  );
                }}
              >
                Save preset
              </Button>
              <Button
                variant="ghost"
                onClick={() => {
                  setDraft(undefined);
                  setMessage("");
                }}
              >
                Cancel
              </Button>
            </div>
          )}
        </fieldset>
      )}
      <p role="status">{message}</p>
    </main>
  );
}
