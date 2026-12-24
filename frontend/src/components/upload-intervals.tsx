"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { Preset } from "@/lib/upload-planner";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";

export function usePresets() {
  const [presets, setPresets] = useState<Preset[]>();
  const [revision, setRevision] = useState(0);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/upload-presets", { signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) throw Error();
        const data = await res.json();
        if (!Array.isArray(data)) throw Error();
        setFailed(false);
        setPresets(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [revision]);
  return { presets, setPresets, failed, reload: () => setRevision((n) => n + 1) };
}

export function UploadIntervals({
  preset,
  change,
  editing = false,
}: {
  preset: Preset;
  change: (value: Preset) => void;
  editing?: boolean;
}) {
  const slots = preset.intervals;
  return (
    <div className="space-y-2.5">
      {slots.map((slot, i) => {
        const update = (patch: Partial<typeof slot>) =>
          change({ ...preset, intervals: slots.map((s, j) => (i === j ? { ...s, ...patch } : s)) });
        return (
          <div
            key={i}
            className="flex flex-wrap items-end gap-2.5 rounded-lg border bg-background/80 p-2.5 text-xs"
          >
            <div className="min-w-28 flex-1">
              {editing ? (
                <label className="block space-y-1">
                  <span className="text-[11px] font-medium text-muted-foreground">
                    Interval {i + 1}
                  </span>
                  <Input
                    className="h-8 text-xs"
                    value={slot.name}
                    onChange={(e) => update({ name: e.target.value })}
                  />
                </label>
              ) : (
                <strong className="flex h-8 items-center text-xs font-medium">{slot.name}</strong>
              )}
            </div>
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-muted-foreground">Start</span>
              <Input
                className="h-8 w-28 text-xs tabular-nums"
                type="time"
                value={slot.start}
                onChange={(e) => update({ start: e.target.value })}
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-muted-foreground">Gap (min)</span>
              <Input
                className="h-8 w-20 text-xs tabular-nums"
                type="number"
                min={1}
                value={slot.gap || ""}
                onChange={(e) => update({ gap: Number(e.target.value) })}
              />
            </label>
            {editing && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-8 px-2 text-xs text-muted-foreground hover:text-destructive"
                disabled={slots.length === 1}
                onClick={() => change({ ...preset, intervals: slots.filter((_, j) => i !== j) })}
              >
                <Trash2 className="size-3.5" />
                <span>Remove</span>
              </Button>
            )}
          </div>
        );
      })}
      {editing && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="gap-1.5 text-xs"
          onClick={() =>
            change({
              ...preset,
              intervals: [...slots, { name: "Interval " + (slots.length + 1), start: "", gap: 30 }],
            })
          }
        >
          <Plus className="size-3.5" />
          <span>Add interval</span>
        </Button>
      )}
    </div>
  );
}
