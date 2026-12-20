"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { toast } from "sonner";
import {
  AlertCircle,
  AlertTriangle,
  CalendarClock,
  Check,
  Clock,
  Loader2,
  RefreshCw,
  Send,
} from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { SocialProviderIcon } from "@/components/social-provider-icon";
import { UploadPreview } from "./upload-preview";
import { dayAt, preview, type Plan } from "@/lib/upload-planner";
import { ClipCover } from "@/components/app/clip-cover";
import { getClipUrl } from "@/lib/clip-actions";
import { cn } from "@/lib/utils";
import {
  connectionLabel,
  parseHashtagInput,
  PROVIDER_LABELS,
  type SocialConnection,
  type SocialPrivacyLevel,
  type SocialProviderStatus,
} from "@/lib/social";
import {
  findPlaceholders,
  publishingCopy,
  PLACEHOLDER_RE,
  type ClipSocialContent,
} from "@/lib/campaigns";
import type { WallClip } from "@/components/app/clip-wall";

interface MatrixReviewDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  taskId: string;
  clips: WallClip[];
  connections: SocialConnection[];
  providers: SocialProviderStatus[];
  onPublished?: () => void | Promise<void>;
}

interface MatrixRowState {
  clipId: string;
  connectionId: string;
  provider: string;
  title: string;
  caption: string;
  hashtags: string;
  privacy: SocialPrivacyLevel;
  stale: boolean;
  warnings: Array<{ code: string; [key: string]: unknown }>;
  userEdited?: boolean;
}

const ALL_PRIVACY_LEVELS: SocialPrivacyLevel[] = ["public", "unlisted", "private"];

function privacyOptionsFor(provider: SocialProviderStatus | undefined): SocialPrivacyLevel[] {
  return provider?.supported_privacy_levels ?? ALL_PRIVACY_LEVELS;
}

function defaultPrivacyFor(provider: SocialProviderStatus | undefined): SocialPrivacyLevel {
  const options = privacyOptionsFor(provider);
  const preferred = provider?.default_privacy_level;
  return preferred && options.includes(preferred) ? preferred : (options[0] ?? "private");
}

function toLocalDateTimeInput(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`;
}

export function MatrixReviewDialog({
  open,
  onOpenChange,
  taskId,
  clips,
  connections,
  providers,
  onPublished,
}: MatrixReviewDialogProps) {
  const t = useTranslations("social");
  const tTask = useTranslations("task");

  const activeConnections = useMemo(
    () =>
      connections.filter(
        (c) =>
          c.status !== "revoked" &&
          c.status !== "reauth_required" &&
          providers.some((p) => p.provider === c.provider && p.configured),
      ),
    [connections, providers],
  );

  const [selectedAccountIds, setSelectedAccountIds] = useState<string[]>([]);
  const [rows, setRows] = useState<Record<string, MatrixRowState>>({});
  const [socialContent, setSocialContent] = useState<ClipSocialContent[]>([]);
  const [isLoadingContent, setIsLoadingContent] = useState(false);
  const [planner, setPlanner] = useState(false);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [schedule, setSchedule] = useState(false);
  const [scheduledFor, setScheduledFor] = useState("");
  const [staggerMinutes, setStaggerMinutes] = useState(5);
  const [staggerMode, setStaggerMode] = useState<"per_account" | "global">("per_account");
  const [preventConflicts, setPreventConflicts] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [regeneratingKey, setRegeneratingKey] = useState<string | null>(null);
  const [submissions, setSubmissions] = useState<
    Record<string, { status: "accepted" | "failed"; message?: string }>
  >({});
  const [error, setError] = useState<string | null>(null);
  const [placeholderValues, setPlaceholderValues] = useState<Record<string, string>>({});

  // Initialize selected accounts when opened
  useEffect(() => {
    if (open && activeConnections.length > 0 && selectedAccountIds.length === 0) {
      setSelectedAccountIds([activeConnections[0].id]);
    }
  }, [open, activeConnections, selectedAccountIds.length]);

  // Load existing social content for all clips in this task
  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    const fetchContent = async () => {
      setIsLoadingContent(true);
      setError(null);
      try {
        const res = await fetch(`/api/tasks/${taskId}/social-content`);
        if (!res.ok) return;
        const data = await res.json();
        if (!cancelled && Array.isArray(data?.content)) {
          setSocialContent(data.content);
        }
      } catch {
        // Fallback to clip text if content fetch fails
      } finally {
        if (!cancelled) setIsLoadingContent(false);
      }
    };
    void fetchContent();
    return () => {
      cancelled = true;
    };
  }, [open, taskId]);

  // Build row states when clips, selected accounts, or socialContent changes
  useEffect(() => {
    if (!open) return;
    setRows((prevRows) => {
      const next: Record<string, MatrixRowState> = {};
      for (const clip of clips) {
        for (const accountId of selectedAccountIds) {
          const connection = activeConnections.find((c) => c.id === accountId);
          if (!connection) continue;
          const key = `${clip.id}:${accountId}`;
          const prev = prevRows[key];
          if (prev?.userEdited) {
            next[key] = prev;
            continue;
          }

          const existing = publishingCopy(socialContent, clip.id, connection.provider);
          const providerSpec = providers.find((p) => p.provider === connection.provider);

          const defaultTitle =
            existing?.title ??
            prev?.title ??
            clip.hook_title ??
            t("clipFallback", { order: clip.clip_order });

          const defaultCaption =
            existing?.caption ??
            prev?.caption ??
            clip.workflow_meta?.post_caption ??
            clip.text ??
            "";

          const defaultTags = existing?.hashtags?.join(", ") ?? prev?.hashtags ?? "";

          next[key] = {
            clipId: clip.id,
            connectionId: accountId,
            provider: connection.provider,
            title: defaultTitle,
            caption: defaultCaption,
            hashtags: defaultTags,
            privacy: prev?.privacy ?? defaultPrivacyFor(providerSpec),
            stale: Boolean(existing?.stale),
            warnings: existing?.warnings ?? [],
            userEdited: false,
          };
        }
      }
      return next;
    });
  }, [open, clips, selectedAccountIds, activeConnections, socialContent, providers, t]);

  const toggleAccount = (id: string) => {
    setSelectedAccountIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const updateRow = (key: string, patch: Partial<MatrixRowState>) => {
    setRows((prev) =>
      prev[key] ? { ...prev, [key]: { ...prev[key], ...patch, userEdited: true } } : prev,
    );
  };

  const setAllPrivacyPublic = () => {
    setRows((prev) => {
      const next = { ...prev };
      for (const key of matrixKeys) {
        const row = next[key];
        if (!row) continue;
        const spec = providers.find((p) => p.provider === row.provider);
        if (privacyOptionsFor(spec).includes("public")) {
          next[key] = { ...row, privacy: "public", userEdited: true };
        }
      }
      return next;
    });
  };

  // Regenerate copy for a single clip × provider
  const handleRegenerateRow = async (clipId: string, provider: string, key: string) => {
    setRegeneratingKey(key);
    try {
      const res = await fetch(`/api/tasks/${taskId}/social-content/regenerate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clip_id: clipId, provider }),
      });
      if (!res.ok) throw new Error(t("captionFailed"));

      await new Promise((r) => setTimeout(r, 2000));
      const contentRes = await fetch(
        `/api/tasks/${taskId}/social-content?clip_id=${clipId}&provider=${provider}`,
      );
      if (contentRes.ok) {
        const data = await contentRes.json();
        const updated = (data?.content as ClipSocialContent[])?.[0];
        if (updated) {
          updateRow(key, {
            title: updated.title ?? rows[key]?.title ?? "",
            caption: updated.caption ?? rows[key]?.caption ?? "",
            hashtags: updated.hashtags?.join(", ") ?? "",
            stale: false,
            warnings: updated.warnings ?? [],
          });
          toast.success(t("toasts.metrics"));
        }
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t("captionFailed"));
    } finally {
      setRegeneratingKey(null);
    }
  };

  const matrixKeys = useMemo(() => {
    const keys: string[] = [];
    for (const clip of clips) {
      for (const accountId of selectedAccountIds) {
        keys.push(`${clip.id}:${accountId}`);
      }
    }
    return keys;
  }, [clips, selectedAccountIds]);

  // Display order in Step 3 follows the Upload Planner sequence when active.
  const orderedMatrixKeys = useMemo(() => {
    if (!planner || !plan || !plan.groups.length) return matrixKeys;
    const seen = new Set<string>();
    const orderedClipIds: string[] = [];
    for (const id of plan.groups.flat()) {
      if (!seen.has(id) && clips.some((c) => c.id === id)) {
        seen.add(id);
        orderedClipIds.push(id);
      }
    }
    for (const clip of clips) {
      if (!seen.has(clip.id)) orderedClipIds.push(clip.id);
    }
    const keys: string[] = [];
    for (const clipId of orderedClipIds) {
      for (const accountId of selectedAccountIds) {
        keys.push(`${clipId}:${accountId}`);
      }
    }
    return keys;
  }, [planner, plan, clips, selectedAccountIds, matrixKeys]);

  // Slot metadata per clip id for displaying planned time badges on copy cards.
  const plannedMetaByClipId = useMemo(() => {
    const map = new Map<string, { label: string; slotName: string; date: string; time: string }>();
    if (!planner || !plan) return map;
    const slots = plan.preset.intervals;
    const result = preview(plan, clips.map((c) => c.id));
    if (!slots.length) return map;
    for (const [groupIndex, group] of plan.groups.entries()) {
      const slot = slots[groupIndex % slots.length];
      const date = plan.date ? dayAt(plan.date, Math.floor(groupIndex / slots.length)) : "";
      for (const clipId of group) {
        const time = result.times.get(clipId)?.label ?? slot.start;
        map.set(clipId, {
          slotName: slot.name,
          date,
          time,
          label: [date, slot.name, time].filter(Boolean).join(" · "),
        });
      }
    }
    return map;
  }, [planner, plan, clips]);

  const batchPlaceholders = useMemo(() => {
    const found = new Set<string>();
    for (const key of matrixKeys) {
      const row = rows[key];
      if (!row) continue;
      findPlaceholders(`${row.title} ${row.caption}`).forEach((placeholder) => found.add(placeholder));
    }
    return [...found].sort();
  }, [matrixKeys, rows]);

  const applyPlaceholderValues = () => {
    const replacements = Object.entries(placeholderValues).filter(([, value]) => value.trim());
    if (replacements.length === 0) return;
    setRows((prev) => {
      const next = { ...prev };
      for (const key of matrixKeys) {
        const row = next[key];
        if (!row) continue;
        let title = row.title;
        let caption = row.caption;
        for (const [placeholder, value] of replacements) {
          const normalized = placeholder.replace(/\s+/g, "");
          const replace = (text: string) =>
            text.replace(PLACEHOLDER_RE, (match) =>
              match.replace(/\s+/g, "") === normalized ? value.trim() : match,
            );
          title = replace(title);
          caption = replace(caption);
        }
        next[key] = { ...row, title, caption, userEdited: true };
      }
      return next;
    });
  };

  useEffect(() => {
    if (!open) {
      setPlanner(false);
      setPlan(null);
      setSubmissions({});
    }
  }, [open]);

  const youtubeOnly =
    selectedAccountIds.length > 0 &&
    selectedAccountIds.every((id) =>
      activeConnections.some((c) => c.id === id && c.provider === "youtube"),
    );
  const hasNonPublicRow = matrixKeys.some((key) => rows[key] && rows[key].privacy !== "public");
  const planned = planner && plan ? preview(plan, clips.map((c) => c.id)) : null;
  const plannerIssue = planner
    ? !youtubeOnly
      ? "Select only YouTube channels."
      : hasNonPublicRow
        ? "Choose public visibility for all planned videos."
        : !planned
          ? "Choose a preset."
          : planned.error
    : "";

  const scheduleValid = !schedule || (Boolean(scheduledFor) && !Number.isNaN(new Date(scheduledFor).getTime()) && new Date(scheduledFor).getTime() > Date.now());

  // Validation
  const validationIssues = useMemo(() => {
    const issues: string[] = [];
    for (const key of matrixKeys) {
      const row = rows[key];
      if (!row) continue;
      const placeholders = findPlaceholders(`${row.title} ${row.caption}`);
      if (placeholders.length > 0) {
        issues.push(t("unresolvedMentionWarning", { placeholder: placeholders.join(", ") }));
      }
      if (row.provider === "youtube" && row.title.length > 100) {
        issues.push(t("charLimitExceeded", { platform: "YouTube", limit: 100 }));
      }
    }
    return issues;
  }, [matrixKeys, rows, t]);

  const remainingCount = matrixKeys.filter((key) => submissions[key]?.status !== "accepted").length;

  const step1Done = selectedAccountIds.length > 0;
  const step2Done = planner ? Boolean(planned && !planned.error && youtubeOnly) : schedule ? scheduleValid : true;
  const step3Done = matrixKeys.length > 0 && validationIssues.length === 0 && !(planner && hasNonPublicRow);

  const publishMode: "now" | "schedule" | "planner" = planner
    ? "planner"
    : schedule
      ? "schedule"
      : "now";

  const scrollToStep = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const handleBatchPublish = async () => {
    if (matrixKeys.length === 0 || isSubmitting || plannerIssue) return;
    const exact = planner && plan ? preview(plan, clips.map((c) => c.id)) : null;
    if (exact?.error) return setError(exact.error);

    if (validationIssues.length > 0) {
      setError(validationIssues[0]);
      return;
    }

    let when: string | undefined;
    if (schedule) {
      const date = new Date(scheduledFor);
      if (!scheduledFor || Number.isNaN(date.getTime()) || date.getTime() <= Date.now()) {
        setError(t("invalidDate"));
        return;
      }
      when = date.toISOString();
    }

    setIsSubmitting(true);
    setError(null);

    // Keep submission order aligned with matrixKeys.
    const postsPayload = matrixKeys
      .filter((key) => submissions[key]?.status !== "accepted")
      .map((key) => {
        const row = rows[key];
        return {
          clip_id: row.clipId,
          social_account_id: row.connectionId,
          title: row.provider === "youtube" ? row.title.trim() : undefined,
          caption: row.caption.trim(),
          hashtags: parseHashtagInput(row.hashtags),
          privacy_level: row.privacy,
          ...(exact
            ? { scheduled_for: exact.times.get(row.clipId)!.iso, youtube_native: true }
            : when
              ? { scheduled_for: when }
              : {}),
        };
      });

    try {
      const res = await fetch("/api/social/posts/batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          task_id: taskId,
          stagger_seconds: schedule ? staggerMinutes * 60 : 0,
          stagger_mode: staggerMode,
          prevent_conflicts: preventConflicts,
          auto_resolve_conflicts: !planner,
          ...(planner ? { conflict_buffer_seconds: 60 } : {}),
          posts: postsPayload,
        }),
      });

      if (!res.ok) {
        throw new Error(t("publishFailed"));
      }

      const data = await res.json();
      const nextSubmissions: typeof submissions = {};

      if (Array.isArray(data?.accepted)) {
        for (const item of data.accepted) {
          const key = `${item.clip_id}:${item.social_account_id}`;
          nextSubmissions[key] = { status: "accepted" };
        }
      }
      if (Array.isArray(data?.failed)) {
        for (const item of data.failed) {
          const key = `${item.clip_id}:${item.social_account_id}`;
          nextSubmissions[key] = { status: "failed", message: item.error };
        }
      }

      setSubmissions((prev) => ({ ...prev, ...nextSubmissions }));

      const acceptedCount = data?.accepted?.length ?? 0;
      const failedCount = data?.failed?.length ?? 0;

      if (failedCount === 0 && acceptedCount > 0) {
        toast.success(
          planner
            ? "Uploads queued. Check each clip for YouTube confirmation."
            : t("batchPublishSuccess", { count: acceptedCount }),
        );
        onOpenChange(false);
      } else if (acceptedCount > 0) {
        toast.warning(
          t("batchPublishPartial", { accepted: acceptedCount, failed: failedCount }),
        );
      } else {
        toast.error(t("publishFailed"));
      }

      if (onPublished && acceptedCount > 0 && !failedCount) {
        await onPublished();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : t("publishFailed"));
    } finally {
      setIsSubmitting(false);
    }
  };

  const footerWarning = plannerIssue || validationIssues[0] || "";
  const footerSummary = !step1Done
    ? ""
    : planner
      ? `${remainingCount} YouTube upload${remainingCount === 1 ? "" : "s"} queued now`
      : schedule
        ? `${remainingCount} post${remainingCount === 1 ? "" : "s"} scheduled`
        : `${remainingCount} post${remainingCount === 1 ? "" : "s"} ready`;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[92dvh] max-w-5xl flex-col gap-0 overflow-hidden p-0">
        {/* Header + Sequence Indicator */}
        <DialogHeader className="shrink-0 space-y-3 border-b px-6 py-4">
          <div className="flex flex-wrap items-start justify-between gap-3 pr-6">
            <div>
              <DialogTitle className="text-lg font-semibold">
                {t("matrixReviewTitle")}
              </DialogTitle>
              <DialogDescription className="mt-0.5 text-xs text-muted-foreground">
                {t("matrixReviewDescription")}
              </DialogDescription>
            </div>
            <div className="flex items-center gap-2">
              {isLoadingContent && (
                <Loader2 className="size-3.5 animate-spin text-muted-foreground" />
              )}
              <Badge variant="outline" className="shrink-0 text-xs font-medium tabular-nums">
                {t("selectedClips", { count: clips.length })}
              </Badge>
              {matrixKeys.length > 0 && (
                <Badge variant="secondary" className="shrink-0 text-xs font-medium tabular-nums">
                  {matrixKeys.length} post{matrixKeys.length === 1 ? "" : "s"}
                </Badge>
              )}
            </div>
          </div>

          {/* 3-Step Sequence Bar */}
          <nav aria-label="Publish steps" className="flex flex-wrap items-center gap-2 text-xs">
            {[
              { id: "matrix-step-accounts", num: 1, label: "Accounts", done: step1Done },
              { id: "matrix-step-timing", num: 2, label: "Timing", done: step2Done },
              { id: "matrix-step-copy", num: 3, label: "Review copy", done: step3Done },
            ].map((step, idx) => (
              <div key={step.id} className="flex items-center gap-2">
                {idx > 0 && <span className="h-px w-4 bg-border" aria-hidden />}
                <button
                  type="button"
                  onClick={() => scrollToStep(step.id)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors hover:bg-muted",
                    step.done
                      ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                      : "border-border bg-background text-muted-foreground",
                  )}
                >
                  <span
                    className={cn(
                      "inline-flex size-4 items-center justify-center rounded-full text-[10px] font-semibold",
                      step.done
                        ? "bg-emerald-600 text-white"
                        : "bg-muted text-muted-foreground",
                    )}
                  >
                    {step.done ? <Check className="size-2.5" /> : step.num}
                  </span>
                  <span>{step.label}</span>
                </button>
              </div>
            ))}
          </nav>
        </DialogHeader>

        {/* Scrollable 3-Step Body */}
        <div className="min-h-0 flex-1 space-y-6 overflow-y-auto p-6">
          {error && (
            <Alert variant="destructive">
              <AlertCircle className="size-4" />
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}

          {/* STEP 1: Destination Accounts */}
          <section id="matrix-step-accounts" className="scroll-mt-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="inline-flex size-5 items-center justify-center rounded-full bg-foreground text-[11px] font-semibold text-background">
                  1
                </span>
                <h3 className="text-sm font-semibold">{t("accounts")}</h3>
                {activeConnections.length > 0 && (
                  <span className="text-xs text-muted-foreground tabular-nums">
                    {selectedAccountIds.length} / {activeConnections.length}
                  </span>
                )}
              </div>
              {activeConnections.length > 1 && (
                <div className="flex items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="h-7 px-2 text-xs"
                    disabled={isSubmitting || selectedAccountIds.length === activeConnections.length}
                    onClick={() => setSelectedAccountIds(activeConnections.map((c) => c.id))}
                  >
                    {t("selectAll")}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="h-7 px-2 text-xs text-muted-foreground"
                    disabled={isSubmitting || selectedAccountIds.length === 0}
                    onClick={() => setSelectedAccountIds([])}
                  >
                    {t("deselectAll")}
                  </Button>
                </div>
              )}
            </div>

            {activeConnections.length === 0 ? (
              <div className="rounded-xl border border-dashed bg-muted/20 p-5 text-center text-xs text-muted-foreground">
                {t.rich("emptyAccounts", {
                  link: (chunks) => (
                    <Link
                      href="/settings/social"
                      className="font-medium text-foreground underline underline-offset-2"
                    >
                      {chunks}
                    </Link>
                  ),
                })}
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                {activeConnections.map((conn) => {
                  const selected = selectedAccountIds.includes(conn.id);
                  const providerName = PROVIDER_LABELS[conn.provider];
                  const label = connectionLabel(conn);
                  const showSubtitle = label !== providerName;
                  return (
                    <button
                      key={conn.id}
                      type="button"
                      onClick={() => toggleAccount(conn.id)}
                      disabled={isSubmitting}
                      aria-pressed={selected}
                      className={cn(
                        "inline-flex items-center gap-2 rounded-xl border px-3 py-2 text-left text-xs transition-all",
                        selected
                          ? "border-foreground/50 bg-muted/80 text-foreground shadow-xs ring-1 ring-foreground/10"
                          : "bg-background text-muted-foreground hover:border-foreground/25 hover:bg-muted/40",
                      )}
                    >
                      <SocialProviderIcon provider={conn.provider} className="size-4 shrink-0" />
                      <div className="leading-tight">
                        <div className="font-medium text-foreground">{providerName}</div>
                        {showSubtitle && (
                          <div className="text-[11px] text-muted-foreground">{label}</div>
                        )}
                      </div>
                      <span
                        className={cn(
                          "ml-1 inline-flex size-4 shrink-0 items-center justify-center rounded-full border",
                          selected
                            ? "border-brand bg-brand text-brand-foreground"
                            : "border-muted-foreground/30",
                        )}
                      >
                        {selected && <Check className="size-2.5" />}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </section>

          {/* STEP 2: Timing & Upload Planner */}
          <section id="matrix-step-timing" className="scroll-mt-4 space-y-3 border-t pt-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="inline-flex size-5 items-center justify-center rounded-full bg-foreground text-[11px] font-semibold text-background">
                  2
                </span>
                <h3 className="text-sm font-semibold">Timing</h3>
                <span className="text-xs text-muted-foreground">
                  Choose when these clips go live
                </span>
              </div>
            </div>

            <div className="grid gap-2 sm:grid-cols-3">
              {/* Publish now */}
              <button
                type="button"
                disabled={isSubmitting}
                aria-pressed={publishMode === "now"}
                onClick={() => {
                  setPlanner(false);
                  setSchedule(false);
                  setError(null);
                }}
                className={cn(
                  "flex items-center gap-2.5 rounded-xl border p-3 text-left text-xs transition-all",
                  publishMode === "now"
                    ? "border-foreground/50 bg-muted/70 shadow-xs ring-1 ring-foreground/10"
                    : "bg-background hover:bg-muted/30",
                )}
              >
                <span
                  className={cn(
                    "inline-flex size-8 shrink-0 items-center justify-center rounded-lg border",
                    publishMode === "now"
                      ? "border-foreground bg-foreground text-background"
                      : "bg-muted text-muted-foreground",
                  )}
                >
                  <Send className="size-4" />
                </span>
                <span className="font-semibold text-foreground">{t("publishNow")}</span>
              </button>

              {/* Schedule for later */}
              <div
                className={cn(
                  "flex items-center gap-2.5 rounded-xl border p-3 text-xs transition-all",
                  publishMode === "schedule"
                    ? "border-foreground/50 bg-muted/70 shadow-xs ring-1 ring-foreground/10"
                    : "bg-background hover:bg-muted/30",
                )}
              >
                <span
                  className={cn(
                    "inline-flex size-8 shrink-0 items-center justify-center rounded-lg border",
                    publishMode === "schedule"
                      ? "border-foreground bg-foreground text-background"
                      : "bg-muted text-muted-foreground",
                  )}
                >
                  <Clock className="size-4" />
                </span>
                <div className="flex items-center gap-2">
                  <Checkbox
                    id="matrix-schedule"
                    checked={schedule}
                    onCheckedChange={(checked) => {
                      setPlanner(false);
                      setSchedule(checked === true);
                      setError(null);
                      if (checked && !scheduledFor) {
                        setScheduledFor(toLocalDateTimeInput(new Date(Date.now() + 60 * 60 * 1000)));
                      }
                    }}
                    disabled={isSubmitting}
                  />
                  <Label htmlFor="matrix-schedule" className="cursor-pointer text-xs font-semibold">
                    {t("scheduleLater")}
                  </Label>
                </div>
              </div>

              {/* Upload Planner (YouTube native) */}
              <Button
                type="button"
                variant="outline"
                aria-pressed={planner}
                disabled={isSubmitting || (!youtubeOnly && !planner)}
                onClick={() => {
                  setSchedule(false);
                  setPlanner(!planner);
                  setError(null);
                }}
                className={cn(
                  "h-auto justify-start gap-2.5 rounded-xl border p-3 text-left text-xs font-semibold transition-all",
                  planner
                    ? "border-foreground/50 bg-muted/70 shadow-xs ring-1 ring-foreground/10 hover:bg-muted/70"
                    : "bg-background hover:bg-muted/30",
                )}
              >
                <span
                  className={cn(
                    "inline-flex size-8 shrink-0 items-center justify-center rounded-lg border",
                    planner
                      ? "border-foreground bg-foreground text-background"
                      : "bg-muted text-muted-foreground",
                  )}
                >
                  <CalendarClock className="size-4" />
                </span>
                <span>Upload Planner</span>
              </Button>
            </div>

            {!youtubeOnly && selectedAccountIds.length > 0 && (
              <p className="text-[11px] text-muted-foreground">
                Upload Planner is available when only YouTube channels are selected.
              </p>
            )}

            {/* Schedule controls */}
            {schedule && (
              <div className="flex flex-wrap items-center gap-4 rounded-xl border bg-muted/20 p-3.5">
                <label className="flex items-center gap-2 text-xs font-medium">
                  <span className="text-muted-foreground">{t("publishAt")}</span>
                  <Input
                    type="datetime-local"
                    value={scheduledFor}
                    disabled={isSubmitting}
                    onChange={(e) => setScheduledFor(e.target.value)}
                    className="h-8 w-44 bg-background text-xs tabular-nums"
                  />
                </label>

                <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <span>{t("staggerPosts")}:</span>
                  <Select
                    value={String(staggerMinutes)}
                    disabled={isSubmitting}
                    onValueChange={(v) => setStaggerMinutes(Number(v))}
                  >
                    <SelectTrigger className="h-8 w-20 bg-background text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="1">1m</SelectItem>
                      <SelectItem value="5">5m</SelectItem>
                      <SelectItem value="10">10m</SelectItem>
                      <SelectItem value="15">15m</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                {selectedAccountIds.length > 1 && (
                  <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <span>{t("staggerMode")}:</span>
                    <Select
                      value={staggerMode}
                      disabled={isSubmitting}
                      onValueChange={(v) => setStaggerMode(v as "per_account" | "global")}
                    >
                      <SelectTrigger className="h-8 w-32 bg-background text-xs">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="per_account">{t("staggerPerAccount")}</SelectItem>
                        <SelectItem value="global">{t("staggerGlobal")}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                )}

                <div className="flex items-center gap-1.5">
                  <Checkbox
                    id="matrix-conflict-prevention"
                    checked={preventConflicts}
                    onCheckedChange={(checked) => setPreventConflicts(Boolean(checked))}
                    disabled={isSubmitting}
                  />
                  <Label
                    htmlFor="matrix-conflict-prevention"
                    className="cursor-pointer text-xs text-muted-foreground"
                    title={t("conflictAutoResolved")}
                  >
                    {t("conflictPrevention")}
                  </Label>
                </div>
              </div>
            )}

            {/* Upload Planner preview board */}
            {planner && (
              <fieldset disabled={isSubmitting} className="min-w-0 space-y-2">
                <UploadPreview
                  clips={clips}
                  plan={plan}
                  change={setPlan}
                  titles={Object.fromEntries(
                    clips.map((c) => [c.id, rows[c.id + ":" + selectedAccountIds[0]]?.title]),
                  )}
                />
                {plannerIssue && plannerIssue !== planned?.error && (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-300">
                    <span className="flex items-center gap-1.5 font-medium">
                      <AlertTriangle className="size-3.5 shrink-0" />
                      {plannerIssue}
                    </span>
                    {youtubeOnly && hasNonPublicRow && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 bg-background text-xs"
                        onClick={setAllPrivacyPublic}
                      >
                        Set all to Public
                      </Button>
                    )}
                  </div>
                )}
              </fieldset>
            )}
          </section>

          {/* STEP 3: Review & Customize Copy */}
          <section id="matrix-step-copy" className="scroll-mt-4 space-y-4 border-t pt-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="inline-flex size-5 items-center justify-center rounded-full bg-foreground text-[11px] font-semibold text-background">
                  3
                </span>
                <h3 className="text-sm font-semibold">Review copy</h3>
                {planner && plan && (
                  <span className="text-xs text-muted-foreground">
                    Ordered by planned publish sequence
                  </span>
                )}
              </div>
              {planner && youtubeOnly && hasNonPublicRow && matrixKeys.length > 0 && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 text-xs"
                  disabled={isSubmitting}
                  onClick={setAllPrivacyPublic}
                >
                  Set all to Public
                </Button>
              )}
            </div>

            {batchPlaceholders.length > 0 && selectedAccountIds.length > 0 && (
              <section
                aria-label={t("batchPlaceholderTitle")}
                className="space-y-3 rounded-xl border border-amber-500/35 bg-amber-500/5 p-4"
              >
                <div>
                  <h4 className="text-sm font-semibold">{t("batchPlaceholderTitle")}</h4>
                  <p className="text-xs text-muted-foreground">
                    {t("batchPlaceholderDescription")}
                  </p>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  {batchPlaceholders.map((placeholder) => (
                    <div key={placeholder} className="space-y-1">
                      <Label htmlFor={`batch-${placeholder}`} className="text-xs">
                        {placeholder}
                      </Label>
                      <Input
                        id={`batch-${placeholder}`}
                        value={placeholderValues[placeholder] ?? ""}
                        disabled={isSubmitting}
                        placeholder={t("batchPlaceholderValue")}
                        onChange={(event) =>
                          setPlaceholderValues((prev) => ({
                            ...prev,
                            [placeholder]: event.target.value,
                          }))
                        }
                      />
                    </div>
                  ))}
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={
                    isSubmitting ||
                    !batchPlaceholders.some((item) => placeholderValues[item]?.trim())
                  }
                  onClick={applyPlaceholderValues}
                >
                  {t("applyPlaceholders")}
                </Button>
              </section>
            )}

            {selectedAccountIds.length === 0 ? (
              <div className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">
                {t("noAccountsSelected")}
              </div>
            ) : (
              <div className="space-y-3">
                {orderedMatrixKeys.map((key, idx) => {
                  const row = rows[key];
                  if (!row) return null;
                  const clip = clips.find((c) => c.id === row.clipId);
                  const connection = activeConnections.find((c) => c.id === row.connectionId);
                  if (!clip || !connection) return null;

                  const submission = submissions[key];
                  const placeholders = findPlaceholders(`${row.title} ${row.caption}`);
                  const isRegenerating = regeneratingKey === key;
                  const isYouTube = row.provider === "youtube";
                  const isTitleTooLong = isYouTube && row.title.length > 100;
                  const isCaptionTooLong = row.caption.length > 2200;
                  const plannedMeta = plannedMetaByClipId.get(row.clipId);
                  const needsPublic = planner && row.privacy !== "public";

                  return (
                    <div
                      key={key}
                      className={cn(
                        "space-y-3 rounded-xl border p-4 transition-colors",
                        submission?.status === "accepted"
                          ? "border-emerald-500/40 bg-emerald-50/20 dark:bg-emerald-950/20"
                          : submission?.status === "failed"
                            ? "border-destructive/40 bg-destructive/5"
                            : needsPublic
                              ? "border-amber-500/40 bg-amber-500/[0.03]"
                              : "bg-card hover:border-foreground/20",
                      )}
                    >
                      {/* Row Header */}
                      <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-2.5">
                        <div className="flex min-w-0 items-center gap-3">
                          <span className="inline-flex size-6 shrink-0 items-center justify-center rounded-md bg-muted text-[11px] font-semibold tabular-nums text-muted-foreground">
                            #{idx + 1}
                          </span>
                          <div className="size-10 shrink-0 overflow-hidden rounded-md bg-stone-900">
                            <ClipCover
                              src={getClipUrl(clip.video_url, clip.filename)}
                              className="aspect-[9/16] size-full object-cover"
                            />
                          </div>
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                              <span className="text-xs font-semibold">
                                {tTask("clipNumber", { order: clip.clip_order })}
                              </span>
                              <span className="text-muted-foreground/40">·</span>
                              <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                                <SocialProviderIcon
                                  provider={connection.provider}
                                  className="size-3.5"
                                />
                                {connectionLabel(connection)}
                              </span>
                              {plannedMeta && (
                                <Badge
                                  variant="secondary"
                                  className="gap-1 text-[10px] font-medium tabular-nums"
                                >
                                  <CalendarClock className="size-3" />
                                  {plannedMeta.label}
                                </Badge>
                              )}
                              {schedule && !planner && (() => {
                                const stepIndex =
                                  staggerMode === "per_account" && selectedAccountIds.length > 0
                                    ? Math.floor(idx / selectedAccountIds.length)
                                    : idx;
                                const offset = stepIndex * staggerMinutes;
                                return offset > 0 ? (
                                  <Badge
                                    variant="outline"
                                    className="text-[10px] font-normal tabular-nums text-muted-foreground"
                                  >
                                    +{offset}m
                                  </Badge>
                                ) : null;
                              })()}
                            </div>
                            {clip.hook_title && (
                              <p className="line-clamp-1 text-xs text-muted-foreground">
                                {clip.hook_title}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          {row.stale && (
                            <Badge
                              variant="outline"
                              className="gap-1 border-amber-500/40 bg-amber-500/10 text-[10px] text-amber-600 dark:text-amber-400"
                            >
                              <AlertTriangle className="size-3" />
                              {t("staleBadge")}
                            </Badge>
                          )}
                          {placeholders.length > 0 && (
                            <Badge variant="destructive" className="gap-1 text-[10px]">
                              <AlertCircle className="size-3" />
                              {t("unresolvedMention")}
                            </Badge>
                          )}
                          {submission?.status === "accepted" && (
                            <Badge
                              variant="outline"
                              className="gap-1 border-emerald-500 text-[10px] text-emerald-600"
                            >
                              <Check className="size-3" />
                              {t("postStatus.queued")}
                            </Badge>
                          )}
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-7 gap-1 px-2 text-xs"
                            disabled={isRegenerating || isSubmitting}
                            onClick={() => handleRegenerateRow(clip.id, row.provider, key)}
                            title={t("regenerate")}
                          >
                            <RefreshCw
                              className={`size-3.5 ${isRegenerating ? "animate-spin" : ""}`}
                            />
                            <span className="hidden sm:inline">{t("regenerate")}</span>
                          </Button>
                        </div>
                      </div>

                      {submission?.message && (
                        <p role="alert" className="text-xs text-destructive">
                          {submission.message}
                        </p>
                      )}

                      {/* Row Content Form */}
                      <div className="grid gap-3 sm:grid-cols-12">
                        {isYouTube && (
                          <div className="space-y-1 sm:col-span-12">
                            <div className="flex items-center justify-between text-xs">
                              <Label htmlFor={`title-${key}`}>{t("title")}</Label>
                              <span
                                className={`text-[10px] tabular-nums ${
                                  isTitleTooLong
                                    ? "font-semibold text-destructive"
                                    : "text-muted-foreground"
                                }`}
                              >
                                {row.title.length} / 100
                              </span>
                            </div>
                            <Input
                              id={`title-${key}`}
                              value={row.title}
                              disabled={isSubmitting}
                              maxLength={100}
                              onChange={(e) => updateRow(key, { title: e.target.value })}
                              className={isTitleTooLong ? "border-destructive" : ""}
                            />
                          </div>
                        )}

                        <div className="space-y-1 sm:col-span-8">
                          <div className="flex items-center justify-between text-xs">
                            <Label htmlFor={`caption-${key}`}>{t("caption")}</Label>
                            <span
                              className={`text-[10px] tabular-nums ${
                                isCaptionTooLong
                                  ? "font-semibold text-destructive"
                                  : "text-muted-foreground"
                              }`}
                            >
                              {row.caption.length} / 2200
                            </span>
                          </div>
                          <Textarea
                            id={`caption-${key}`}
                            value={row.caption}
                            disabled={isSubmitting}
                            rows={3}
                            maxLength={2200}
                            onChange={(e) => updateRow(key, { caption: e.target.value })}
                          />
                        </div>

                        <div className="space-y-3 sm:col-span-4">
                          <div className="space-y-1">
                            <Label htmlFor={`tags-${key}`} className="text-xs">
                              {t("hashtags")}
                            </Label>
                            <Input
                              id={`tags-${key}`}
                              value={row.hashtags}
                              disabled={isSubmitting}
                              placeholder={t("hashtagsPlaceholder")}
                              onChange={(e) => updateRow(key, { hashtags: e.target.value })}
                              className="text-xs"
                            />
                          </div>

                          <div className="space-y-1">
                            <Label htmlFor={`privacy-${key}`} className="text-xs">
                              {t("visibilityLabel")}
                            </Label>
                            <Select
                              value={row.privacy}
                              disabled={isSubmitting}
                              onValueChange={(val) =>
                                updateRow(key, { privacy: val as SocialPrivacyLevel })
                              }
                            >
                              <SelectTrigger
                                id={`privacy-${key}`}
                                className={cn(
                                  "h-8 text-xs",
                                  needsPublic && "border-amber-500 ring-1 ring-amber-500/40",
                                )}
                              >
                                <SelectValue />
                              </SelectTrigger>
                              <SelectContent>
                                {privacyOptionsFor(
                                  providers.find((p) => p.provider === row.provider),
                                ).map((level) => (
                                  <SelectItem key={level} value={level} className="text-xs">
                                    {t(`privacy.${level}`)}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>

        {/* Clean Action Footer */}
        <DialogFooter className="shrink-0 flex flex-col items-stretch justify-between gap-3 border-t bg-muted/20 px-6 py-3.5 sm:flex-row sm:items-center">
          <div className="min-w-0 text-xs">
            {footerWarning ? (
              <p className="flex items-center gap-1.5 text-amber-700 dark:text-amber-300">
                <AlertTriangle className="size-3.5 shrink-0" />
                <span className="truncate">{footerWarning}</span>
              </p>
            ) : footerSummary ? (
              <p className="text-muted-foreground tabular-nums">{footerSummary}</p>
            ) : null}
          </div>

          <div className="flex items-center justify-end gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => onOpenChange(false)}
              disabled={isSubmitting}
            >
              {t("cancel")}
            </Button>
            <Button
              size="sm"
              onClick={handleBatchPublish}
              disabled={
                isSubmitting ||
                Boolean(plannerIssue) ||
                matrixKeys.length === 0 ||
                validationIssues.length > 0
              }
              className="gap-1.5"
            >
              {isSubmitting ? (
                <Loader2 className="size-4 animate-spin" />
              ) : planner ? (
                <CalendarClock className="size-4" />
              ) : schedule ? (
                <Clock className="size-4" />
              ) : (
                <Send className="size-4" />
              )}
              {planner
                ? isSubmitting
                  ? "Queuing uploads…"
                  : "Schedule on YouTube"
                : isSubmitting
                  ? schedule
                    ? t("scheduling")
                    : t("publishing")
                  : schedule
                    ? t("scheduleAll")
                    : t("publishAll")}
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
