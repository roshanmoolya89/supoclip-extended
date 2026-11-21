"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";

import { StatusBadge } from "@/components/app/status-badge";
import { Button } from "@/components/ui/button";
import { parseApiError } from "@/lib/api-error";
import { sourceClock } from "@/lib/source-parts";

type BatchPart = {
  task_id: string | null;
  part_index: number;
  start_seconds: number;
  end_seconds: number;
  status: string;
  progress: number;
  progress_message?: string | null;
  youtube_retry_at?: string | null;
};

type Batch = {
  source_title: string;
  source_duration_seconds: number;
  progress: number;
  status: string;
  is_planning?: boolean;
  waiting_for_gemini?: boolean;
  parts: BatchPart[];
};

export default function SourceBatchPage() {
  const { id } = useParams<{ id: string }>();
  const t = useTranslations("home.sourceParts");
  const [batch, setBatch] = useState<Batch | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [action, setAction] = useState<string | null>(null);
  const path = `/api/tasks/batches/${encodeURIComponent(id)}`;
  const failed = t("requestFailed");

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const response = await fetch(path, { cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error((await parseApiError(response, failed)).message);
        const next = await response.json() as Batch;
        if (!controller.signal.aborted) setBatch(next);
        if (!next.parts.some((part) => part.status === "queued" || part.status === "processing")) return;
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : failed);
      }
      if (!controller.signal.aborted) timer = setTimeout(refresh, 3000);
    }
    if (!action) void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, failed, action]);

  async function mutate(kind: "cancel" | "retry", taskId?: string) {
    setAction(taskId ?? kind);
    setError(null);
    try {
      const response = await fetch(`${path}/${kind}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: taskId ? JSON.stringify({ task_id: taskId }) : undefined,
      });
      if (!response.ok) throw new Error((await parseApiError(response, failed)).message);
    } catch (err) {
      setError(err instanceof Error ? err.message : failed);
    } finally {
      setAction(null);
    }
  }

  const workPending = batch?.parts.some((part) => part.status === "queued" || part.status === "processing");
  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-4 py-6 sm:px-8 md:py-8">
      <Link href="/list" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-3.5" />{t("backToGenerations")}
      </Link>
      {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
      {!batch && !error && <p className="text-sm text-muted-foreground" role="status">{t("loading")}</p>}
      {batch && (
        <>
          <header className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h1 className="break-words font-display text-2xl font-bold tracking-tight">{batch.source_title}</h1>
              {workPending && <Button variant="outline" disabled={Boolean(action)} onClick={() => void mutate("cancel")}>{t("cancelBatch")}</Button>}
            </div>
            <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
              {batch.is_planning ? <span role="status">{t(batch.waiting_for_gemini ? "waitingForGemini" : "planningHighlights")}</span> : batch.status === "partially_failed"
                ? <span className="font-medium text-destructive">{t("partialFailure")}</span>
                : <StatusBadge status={batch.status === "failed" ? "error" : batch.status} />}
              <span>{t("partCount", { count: batch.parts.length })}</span>
              <span className="tabular-nums">{sourceClock(batch.source_duration_seconds)}</span>
              <span className="tabular-nums">{batch.progress}%</span>
            </div>
            <progress aria-label={t("batchProgress")} className="block h-2 w-full accent-primary" value={batch.progress} max={100} />
          </header>
          <ol className="divide-y rounded-xl border">
            {batch.parts.map((part) => (
              <li key={part.part_index} className="flex flex-wrap items-center justify-between gap-3 p-4 sm:px-5">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold">{t("partLabel", { part: part.part_index + 1 })}</span>
                    {part.status === "deleted" ? <span className="text-xs text-muted-foreground">{t("partDeleted")}</span> : <StatusBadge status={part.status} />}
                  </div>
                  <p className="text-sm tabular-nums text-muted-foreground">{sourceClock(part.start_seconds)} – {sourceClock(part.end_seconds)}</p>
                  {part.status === "processing" && <p className="text-xs tabular-nums text-muted-foreground">{part.progress}%</p>}
                  {part.status === "queued" && part.youtube_retry_at && part.progress_message && (
                    <p className="text-sm text-muted-foreground">{part.progress_message}</p>
                  )}
                  {part.status === "error" && part.progress_message && <p className="text-sm text-destructive">{part.progress_message}</p>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {part.task_id && part.status === "error" && batch.status !== "cancelled" && (
                    <Button size="sm" variant="outline" disabled={Boolean(action)} onClick={() => void mutate("retry", part.task_id ?? undefined)}>{t("retryPart")}</Button>
                  )}
                  {part.task_id && (
                    <Button asChild size="sm" variant="ghost">
                      <Link href={`/tasks/${part.task_id}`}>{t("viewPart")}<ArrowRight className="size-3.5" /></Link>
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </>
      )}
    </main>
  );
}
