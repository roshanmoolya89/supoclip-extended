"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, Copy, Hash, Loader2, RefreshCw, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { SocialProviderIcon } from "@/components/social-provider-icon";
import { cn } from "@/lib/utils";
import type { ClipSocialContent } from "@/lib/campaigns";
import { CAMPAIGN_PLATFORM_LABELS } from "@/lib/campaigns";
import { PROVIDER_LABELS, type SocialProviderId } from "@/lib/social";

interface ClipSocialCopyProps {
  taskId: string;
  clipId: string;
  initialContent?: ClipSocialContent[];
  onContentUpdated?: () => void;
  className?: string;
}

function platformName(provider: string): string {
  const norm = provider.toLowerCase();
  return (
    PROVIDER_LABELS[norm as SocialProviderId] ||
    CAMPAIGN_PLATFORM_LABELS[norm] ||
    provider.charAt(0).toUpperCase() + provider.slice(1)
  );
}

function formatCombinedPost(
  title?: string | null,
  caption?: string | null,
  hashtags: string[] = []
): string {
  const parts: string[] = [];
  if (title && title.trim()) {
    parts.push(title.trim());
  }
  if (caption && caption.trim()) {
    parts.push(caption.trim());
  }
  if (hashtags && hashtags.length > 0) {
    const formattedTags = hashtags
      .map((tag) => (tag.startsWith("#") ? tag : `#${tag}`))
      .join(" ");
    parts.push(formattedTags);
  }
  return parts.join("\n\n");
}

function formatHashtagsOnly(hashtags: string[] = []): string {
  return hashtags.map((tag) => (tag.startsWith("#") ? tag : `#${tag}`)).join(" ");
}

export function ClipSocialCopy({
  taskId,
  clipId,
  initialContent,
  onContentUpdated,
  className,
}: ClipSocialCopyProps) {
  const t = useTranslations("social");
  const [contentList, setContentList] = useState<ClipSocialContent[]>(initialContent ?? []);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [activePlatform, setActivePlatform] = useState<string>("");
  const [copiedCombined, setCopiedCombined] = useState(false);
  const [copiedTags, setCopiedTags] = useState(false);

  // Sync initialContent if supplied
  useEffect(() => {
    if (initialContent && initialContent.length > 0) {
      setContentList(initialContent);
    }
  }, [initialContent]);

  // Fetch content for this clip
  const loadContent = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`/api/tasks/${taskId}/social-content?clip_id=${clipId}`, {
        cache: "no-store",
      });
      if (res.ok) {
        const data = await res.json();
        const items: ClipSocialContent[] = Array.isArray(data?.content) ? data.content : [];
        setContentList(items);
        if (items.length > 0 && !items.some((i) => i.provider === activePlatform)) {
          setActivePlatform(items[0].provider);
        }
      }
    } catch {
      // silent
    } finally {
      setLoading(false);
    }
  }, [taskId, clipId, activePlatform]);

  useEffect(() => {
    if (!initialContent || initialContent.length === 0) {
      void loadContent();
    }
  }, [initialContent, loadContent]);

  // Set default active platform once content is available
  useEffect(() => {
    if (contentList.length > 0) {
      if (!activePlatform || !contentList.some((c) => c.provider === activePlatform)) {
        setActivePlatform(contentList[0].provider);
      }
    }
  }, [contentList, activePlatform]);

  const currentItem = useMemo(() => {
    return contentList.find((c) => c.provider === activePlatform) ?? contentList[0] ?? null;
  }, [contentList, activePlatform]);

  const handleGenerate = async (provider?: string) => {
    setGenerating(true);
    try {
      const target = provider || activePlatform || "youtube";
      const res = await fetch("/api/social/captions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ task_id: taskId, clip_id: clipId, provider: target }),
      });
      if (!res.ok) {
        toast.error(t("captionFailed"));
        return;
      }
      toast.success(t("captionSuccess") || "Captions generated!");
      await loadContent();
      onContentUpdated?.();
    } catch {
      toast.error(t("captionFailed"));
    } finally {
      setGenerating(false);
    }
  };

  const copyToClipboard = async (text: string, type: "combined" | "tags") => {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(text);
      } else {
        const textarea = document.createElement("textarea");
        textarea.value = text;
        textarea.style.position = "fixed";
        textarea.style.opacity = "0";
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand("copy");
        document.body.removeChild(textarea);
      }

      if (type === "combined") {
        setCopiedCombined(true);
        setTimeout(() => setCopiedCombined(false), 2000);
        toast.success(t("copiedPost") || "Caption & hashtags copied to clipboard!");
      } else {
        setCopiedTags(true);
        setTimeout(() => setCopiedTags(false), 2000);
        toast.success(t("copiedHashtags") || "Hashtags copied to clipboard!");
      }
    } catch {
      toast.error(t("toasts.actionFailed") || "Failed to copy");
    }
  };

  if (!taskId || !clipId) {
    return null;
  }

  const hashtags = currentItem?.hashtags ?? [];
  const combinedText = formatCombinedPost(
    currentItem?.title,
    currentItem?.caption,
    hashtags
  );
  const tagsOnlyText = formatHashtagsOnly(hashtags);

  return (
    <section className={cn("rounded-xl border bg-card p-4 text-card-foreground shadow-xs", className)}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-3">
        <div className="flex items-center gap-2">
          <span className="font-semibold text-sm">{t("postCopy") || "Post Copy & Captions"}</span>
          {contentList.length > 0 && (
            <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
              {contentList.length} {contentList.length === 1 ? "platform" : "platforms"}
            </span>
          )}
        </div>

        {contentList.length > 0 && (
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={generating || loading}
              onClick={() => handleGenerate(currentItem?.provider)}
              className="h-7 gap-1 px-2 text-xs"
              title="Regenerate captions for this platform"
            >
              {generating ? (
                <Loader2 className="size-3 animate-spin" />
              ) : (
                <RefreshCw className="size-3" />
              )}
              <span>{t("regenerate") || "Regenerate"}</span>
            </Button>
          </div>
        )}
      </div>

      {loading && contentList.length === 0 ? (
        <div className="flex items-center justify-center py-6 text-sm text-muted-foreground">
          <Loader2 className="mr-2 size-4 animate-spin" />
          <span>Loading captions…</span>
        </div>
      ) : contentList.length === 0 ? (
        <div className="flex flex-col items-center justify-center gap-3 py-6 text-center">
          <p className="text-sm text-muted-foreground">
            {t("noCaptionsYet") || "No social captions generated yet for this clip."}
          </p>
          <Button
            type="button"
            size="sm"
            disabled={generating}
            onClick={() => handleGenerate("youtube")}
            className="gap-1.5"
          >
            {generating ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Sparkles className="size-4 text-brand" />
            )}
            <span>{generating ? t("generatingCaption") : (t("generateCaption") || "Generate Captions")}</span>
          </Button>
        </div>
      ) : (
        <div className="mt-3 space-y-3.5">
          {/* Platform Switcher Tabs */}
          <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="Social platforms">
            {contentList.map((item) => {
              const active = item.provider === activePlatform;
              return (
                <button
                  key={item.provider}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setActivePlatform(item.provider)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors hover:bg-accent",
                    active
                      ? "border-foreground bg-accent text-foreground shadow-xs"
                      : "border-transparent bg-muted/60 text-muted-foreground hover:text-foreground"
                  )}
                >
                  <SocialProviderIcon provider={item.provider} className="size-3.5" />
                  <span>{platformName(item.provider)}</span>
                </button>
              );
            })}
          </div>

          {/* Title (if present for this platform) */}
          {currentItem?.title && (
            <div className="space-y-1">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t("title") || "Title"}
              </span>
              <p className="rounded-lg bg-muted/40 p-2.5 text-sm font-medium leading-snug">
                {currentItem.title}
              </p>
            </div>
          )}

          {/* Caption / Description Body */}
          <div className="space-y-1">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              {t("caption") || "Caption"}
            </span>
            <div className="max-h-48 overflow-y-auto whitespace-pre-wrap rounded-lg bg-muted/40 p-2.5 text-sm leading-relaxed text-foreground">
              {currentItem?.caption || <span className="italic text-muted-foreground">No caption text</span>}
            </div>
          </div>

          {/* Hashtags */}
          {hashtags.length > 0 && (
            <div className="space-y-1.5">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t("hashtags") || "Hashtags"}
              </span>
              <div className="flex flex-wrap items-center gap-1.5">
                {hashtags.map((tag) => (
                  <span
                    key={tag}
                    className="inline-flex items-center rounded-md bg-brand/10 px-2 py-0.5 text-xs font-medium text-brand dark:bg-brand/20"
                  >
                    {tag.startsWith("#") ? tag : `#${tag}`}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Copy Actions Footer */}
          <div className="flex flex-wrap items-center gap-2 pt-2 border-t">
            <Button
              type="button"
              size="sm"
              onClick={() => copyToClipboard(combinedText, "combined")}
              className="gap-1.5 font-medium"
            >
              {copiedCombined ? (
                <Check className="size-4 text-emerald-400" />
              ) : (
                <Copy className="size-4" />
              )}
              <span>{copiedCombined ? "Copied!" : (t("copyPost") || "Copy Caption & Hashtags")}</span>
            </Button>

            {hashtags.length > 0 && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => copyToClipboard(tagsOnlyText, "tags")}
                className="gap-1.5 text-xs"
              >
                {copiedTags ? (
                  <Check className="size-3.5 text-emerald-400" />
                ) : (
                  <Hash className="size-3.5" />
                )}
                <span>{copiedTags ? "Copied!" : (t("copyHashtags") || "Copy Hashtags")}</span>
              </Button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
