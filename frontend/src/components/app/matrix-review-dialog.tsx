"use client";

import { useEffect, useMemo, useState } from "react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";
import {
  AlertCircle,
  AlertTriangle,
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
import { ClipCover } from "@/components/app/clip-cover";
import { getClipUrl } from "@/lib/clip-actions";
import {
  parseHashtagInput,
  PROVIDER_LABELS,
  type SocialConnection,
  type SocialPrivacyLevel,
  type SocialProviderStatus,
} from "@/lib/social";
import {
  findPlaceholders,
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

          const existing = socialContent.find(
            (sc) => sc.clip_id === clip.id && sc.provider === connection.provider,
          );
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

      // Polling a couple of times for updated content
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
          const replace = (text: string) => text.replace(PLACEHOLDER_RE, (match) =>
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

  const handleBatchPublish = async () => {
    if (matrixKeys.length === 0 || isSubmitting) return;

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

    const postsPayload = matrixKeys.map((key) => {
      const row = rows[key];
      return {
        clip_id: row.clipId,
        social_account_id: row.connectionId,
        title: row.provider === "youtube" ? row.title.trim() : undefined,
        caption: row.caption.trim(),
        hashtags: parseHashtagInput(row.hashtags),
        privacy_level: row.privacy,
        ...(when ? { scheduled_for: when } : {}),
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
          auto_resolve_conflicts: true,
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

      setSubmissions(nextSubmissions);

      const acceptedCount = data?.accepted?.length ?? 0;
      const failedCount = data?.failed?.length ?? 0;

      if (failedCount === 0 && acceptedCount > 0) {
        toast.success(t("batchPublishSuccess", { count: acceptedCount }));
        onOpenChange(false);
      } else if (acceptedCount > 0) {
        toast.warning(
          t("batchPublishPartial", { accepted: acceptedCount, failed: failedCount }),
        );
      } else {
        toast.error(t("publishFailed"));
      }

      if (onPublished) {
        await onPublished();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : t("publishFailed"));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92dvh] max-w-5xl gap-0 overflow-hidden p-0 flex flex-col">
        <DialogHeader className="border-b px-6 py-4">
          <div className="flex items-center justify-between gap-4">
            <div>
              <DialogTitle className="text-lg font-semibold">
                {t("matrixReviewTitle")}
              </DialogTitle>
              <DialogDescription className="text-xs text-muted-foreground mt-0.5">
                {t("matrixReviewDescription")}
              </DialogDescription>
            </div>
            <div className="flex items-center gap-2">
              {isLoadingContent && (
                <Loader2 className="size-3.5 animate-spin text-muted-foreground" />
              )}
              <Badge variant="outline" className="shrink-0 text-xs font-medium">
                {t("selectedClips", { count: clips.length })}
              </Badge>
            </div>
          </div>

          {/* Connected Account Selectors */}
          <div className="mt-3 flex flex-wrap items-center gap-2 pt-2 border-t">
            <span className="text-xs font-medium text-muted-foreground mr-1">
              {t("accounts")}:
            </span>
            {activeConnections.map((conn) => {
              const selected = selectedAccountIds.includes(conn.id);
              return (
                <button
                  key={conn.id}
                  type="button"
                  onClick={() => toggleAccount(conn.id)}
                  disabled={isSubmitting}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                    selected
                      ? "border-foreground/40 bg-muted text-foreground shadow-xs"
                      : "text-muted-foreground hover:bg-muted/40"
                  }`}
                >
                  <SocialProviderIcon provider={conn.provider} className="size-3.5" />
                  <span>{PROVIDER_LABELS[conn.provider]}</span>
                  {selected && <Check className="size-3 text-brand" />}
                </button>
              );
            })}
          </div>
        </DialogHeader>

        {/* Matrix Grid */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {error && (
            <Alert variant="destructive">
              <AlertCircle className="size-4" />
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}

          {batchPlaceholders.length > 0 && selectedAccountIds.length > 0 && (
            <section aria-label={t("batchPlaceholderTitle")} className="rounded-xl border bg-muted/30 p-4 space-y-3">
              <div>
                <h3 className="text-sm font-semibold">{t("batchPlaceholderTitle")}</h3>
                <p className="text-xs text-muted-foreground">{t("batchPlaceholderDescription")}</p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {batchPlaceholders.map((placeholder) => (
                  <div key={placeholder} className="space-y-1">
                    <Label htmlFor={`batch-${placeholder}`} className="text-xs">{placeholder}</Label>
                    <Input
                      id={`batch-${placeholder}`}
                      value={placeholderValues[placeholder] ?? ""}
                      disabled={isSubmitting}
                      placeholder={t("batchPlaceholderValue")}
                      onChange={(event) => setPlaceholderValues((prev) => ({ ...prev, [placeholder]: event.target.value }))}
                    />
                  </div>
                ))}
              </div>
              <Button type="button" size="sm" variant="secondary" disabled={isSubmitting || !batchPlaceholders.some((item) => placeholderValues[item]?.trim())} onClick={applyPlaceholderValues}>
                {t("applyPlaceholders")}
              </Button>
            </section>
          )}

          {selectedAccountIds.length === 0 ? (
            <div className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">
              {t("noAccountsSelected")}
            </div>
          ) : (
            <div className="space-y-4">
              {matrixKeys.map((key) => {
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

                return (
                  <div
                    key={key}
                    className={`rounded-xl border p-4 transition-colors space-y-3 ${
                      submission?.status === "accepted"
                        ? "border-emerald-500/40 bg-emerald-50/20 dark:bg-emerald-950/20"
                        : submission?.status === "failed"
                        ? "border-destructive/40 bg-destructive/5"
                        : "bg-card hover:border-foreground/20"
                    }`}
                  >
                    {/* Row Header */}
                    <div className="flex flex-wrap items-center justify-between gap-3 pb-2 border-b">
                      <div className="flex items-center gap-3">
                        <div className="size-10 overflow-hidden rounded-md bg-stone-900 shrink-0">
                          <ClipCover
                            src={getClipUrl(clip.video_url, clip.filename)}
                            className="aspect-[9/16] size-full object-cover"
                          />
                        </div>
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-semibold">
                              {tTask("clipNumber", { order: clip.clip_order })}
                            </span>
                            <span className="text-muted-foreground/40">·</span>
                            <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                              <SocialProviderIcon provider={connection.provider} className="size-3.5" />
                              {PROVIDER_LABELS[connection.provider]}
                            </span>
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
                          <Badge variant="outline" className="border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400 gap-1 text-[10px]">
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
                          <Badge variant="outline" className="border-emerald-500 text-emerald-600 gap-1 text-[10px]">
                            <Check className="size-3" />
                            {t("postStatus.queued")}
                          </Badge>
                        )}
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-7 px-2 text-xs gap-1"
                          disabled={isRegenerating || isSubmitting}
                          onClick={() => handleRegenerateRow(clip.id, row.provider, key)}
                          title={t("regenerate")}
                        >
                          <RefreshCw className={`size-3.5 ${isRegenerating ? "animate-spin" : ""}`} />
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
                        <div className="sm:col-span-12 space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <Label htmlFor={`title-${key}`}>{t("title")}</Label>
                            <span className={`text-[10px] tabular-nums ${isTitleTooLong ? "text-destructive font-semibold" : "text-muted-foreground"}`}>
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

                      <div className="sm:col-span-8 space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <Label htmlFor={`caption-${key}`}>{t("caption")}</Label>
                          <span className={`text-[10px] tabular-nums ${isCaptionTooLong ? "text-destructive font-semibold" : "text-muted-foreground"}`}>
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

                      <div className="sm:col-span-4 space-y-3">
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
                            onValueChange={(val) => updateRow(key, { privacy: val as SocialPrivacyLevel })}
                          >
                            <SelectTrigger id={`privacy-${key}`} className="h-8 text-xs">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              {privacyOptionsFor(providers.find((p) => p.provider === row.provider)).map((level) => (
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
        </div>

        {/* Footer & Schedule Controls */}
        <DialogFooter className="border-t bg-muted/20 px-6 py-4 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-4 w-full sm:w-auto">
            <div className="flex items-center gap-2">
              <Checkbox
                id="matrix-schedule"
                checked={schedule}
                onCheckedChange={(checked) => {
                  setSchedule(checked === true);
                  if (checked && !scheduledFor) {
                    setScheduledFor(toLocalDateTimeInput(new Date(Date.now() + 60 * 60 * 1000)));
                  }
                }}
                disabled={isSubmitting}
              />
              <Label htmlFor="matrix-schedule" className="text-xs font-medium cursor-pointer">
                {t("scheduleLater")}
              </Label>
            </div>

            {schedule && (
              <div className="flex flex-wrap items-center gap-3">
                <Input
                  type="datetime-local"
                  value={scheduledFor}
                  disabled={isSubmitting}
                  onChange={(e) => setScheduledFor(e.target.value)}
                  className="h-8 text-xs w-44"
                />
                <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <span>{t("staggerPosts")}:</span>
                  <Select
                    value={String(staggerMinutes)}
                    disabled={isSubmitting}
                    onValueChange={(v) => setStaggerMinutes(Number(v))}
                  >
                    <SelectTrigger className="h-8 text-xs w-20">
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
                      <SelectTrigger className="h-8 text-xs w-28">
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
                    className="text-xs text-muted-foreground cursor-pointer"
                    title={t("conflictAutoResolved")}
                  >
                    {t("conflictPrevention")}
                  </Label>
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2 w-full sm:w-auto justify-end">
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
              disabled={isSubmitting || matrixKeys.length === 0 || validationIssues.length > 0}
              className="gap-1.5"
            >
              {isSubmitting ? (
                <Loader2 className="size-4 animate-spin" />
              ) : schedule ? (
                <Clock className="size-4" />
              ) : (
                <Send className="size-4" />
              )}
              {isSubmitting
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
