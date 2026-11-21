"use client";

import { useRef, useState } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { formatSupportMessage, parseApiError } from "@/lib/api-error";
import { parseSourceClock, sourceClock, type SourceChoices, type SourceSelection } from "@/lib/source-parts";
import { taskPathFromCreate } from "@/lib/task-create";

export function SourceRangeDialog({ choices, payload, onClose }: {
  choices: SourceChoices;
  payload: Record<string, unknown>;
  onClose: () => void;
}) {
  const t = useTranslations("home.sourceParts");
  const duration = choices.source_duration_seconds;
  const limit = choices.part_limit_seconds;
  const sizes = choices.part_size_options_seconds;
  const [mode, setMode] = useState<SourceSelection["mode"]>("single_range");
  const [start, setStart] = useState("00:00:00");
  const [end, setEnd] = useState(sourceClock(Math.min(duration, limit)));
  const [size, setSize] = useState(sizes.at(-1) ?? 0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);
  const keys = useRef(new Map<string, string>());

  const first = parseSourceClock(start);
  const last = parseSourceClock(end);
  const selection: SourceSelection | null = mode === "split_full_source"
    ? (size ? { mode, part_size_seconds: size } : null)
    : (first !== null && last !== null && first < last && last <= duration && last - first <= limit
      ? { mode, range_start_seconds: first, range_end_seconds: last }
      : null);
  const partCount = size ? Math.ceil(duration / size) : 0;
  const minutes = selection?.mode === "single_range"
    ? Math.ceil((selection.range_end_seconds - selection.range_start_seconds) / 60)
    : Math.ceil(duration / 60);

  async function confirm(event: React.FormEvent) {
    event.preventDefault();
    if (!selection || inFlight.current) return;
    inFlight.current = true;
    setIsSubmitting(true);
    setError(null);
    const serialized = JSON.stringify(selection);
    const key = keys.current.get(serialized) ?? crypto.randomUUID();
    keys.current.set(serialized, key);
    try {
      const response = await fetch("/api/tasks/create", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": key },
        body: JSON.stringify({ ...payload, source_processing: selection }),
      });
      if (!response.ok) throw new Error(formatSupportMessage(await parseApiError(response, t("requestFailed"))));
      const result = await response.json();
      if (!result.batch_id && !result.task_id) throw new Error(t("requestFailed"));
      window.location.href = taskPathFromCreate(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("requestFailed"));
      inFlight.current = false;
      setIsSubmitting(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !isSubmitting) onClose(); }}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t("chooseTitle")}</DialogTitle>
          <DialogDescription>{t("chooseDescription", { duration: sourceClock(duration), limit: sourceClock(limit) })}</DialogDescription>
        </DialogHeader>
        <form onSubmit={confirm} className="space-y-4">
          <fieldset disabled={isSubmitting} className="space-y-3">
            <label className="flex items-center gap-2 rounded-lg border p-3 text-sm font-medium">
              <input type="radio" name="source-mode" checked={mode === "single_range"} onChange={() => setMode("single_range")} />
              {t("oneSection")}
            </label>
            {mode === "single_range" && (
              <div className="grid grid-cols-2 gap-3">
                <label className="space-y-1 text-sm">{t("start")}<Input value={start} placeholder="00:00:00" onChange={(event) => setStart(event.target.value)} /></label>
                <label className="space-y-1 text-sm">{t("end")}<Input value={end} placeholder="01:30:00" onChange={(event) => setEnd(event.target.value)} /></label>
                {!selection && <p className="col-span-2 text-sm text-destructive" role="alert">{t("invalidRange")}</p>}
              </div>
            )}
            {sizes.length > 0 && (
              <label className="flex items-center gap-2 rounded-lg border p-3 text-sm font-medium">
                <input type="radio" name="source-mode" checked={mode === "split_full_source"} onChange={() => setMode("split_full_source")} />
                {t("fullSource")}
              </label>
            )}
            {mode === "split_full_source" && (
              <div className="space-y-2">
                <fieldset className="flex flex-wrap gap-2">
                  <legend className="sr-only">{t("partSize")}</legend>
                  {sizes.map((seconds) => (
                    <label key={seconds} className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm">
                      <input type="radio" name="part-size" checked={size === seconds} onChange={() => setSize(seconds)} />
                      {t("minutesPerPart", { minutes: seconds / 60 })}
                    </label>
                  ))}
                </fieldset>
                <p className="text-sm font-medium">{t("partCount", { count: partCount })}</p>
                <ol className="max-h-32 space-y-0.5 overflow-y-auto text-sm tabular-nums text-muted-foreground">
                  {Array.from({ length: partCount }, (_, index) => (
                    <li key={index}>{sourceClock(index * size)} – {sourceClock(Math.min((index + 1) * size, duration))}</li>
                  ))}
                </ol>
              </div>
            )}
          </fieldset>
          {selection && <p className="text-sm text-muted-foreground">{t("processingMinutes", { minutes })}</p>}
          {choices.range_download_capability === "download_then_trim" && <p className="text-sm text-muted-foreground">{t("fullDownload")}</p>}
          {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>{t("back")}</Button>
            <Button type="submit" disabled={!selection || isSubmitting}>{isSubmitting ? t("starting") : t("confirm")}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
