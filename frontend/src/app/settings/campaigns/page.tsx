"use client";

import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { Loader2, Megaphone, Plus, Sparkles, Star, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { PROVIDER_LABELS, type SocialProviderId } from "@/lib/social";
import {
  CAMPAIGN_PLATFORMS,
  formatHashtagList,
  parseHashtagInput,
  type Campaign,
  type CampaignPayload,
} from "@/lib/campaigns";

const SECTION_HEADING = "mb-3 text-sm font-medium uppercase tracking-wide text-muted-foreground";

type Draft = {
  name: string;
  description: string;
  is_default: boolean;
  platforms: string[];
  caption_structure: string;
  title_rules: string;
  credits_line: string;
  mention_policy: string;
  tone: string;
  topics_to_avoid: string;
  required_hashtags: string;
  max_hashtags: string;
  overrides: Record<string, { caption_structure: string; hashtags: string }>;
};

const OVERRIDE_PLATFORMS: Array<SocialProviderId> = ["youtube", "instagram"];

function emptyDraft(): Draft {
  return {
    name: "",
    description: "",
    is_default: false,
    platforms: [],
    caption_structure: "",
    title_rules: "",
    credits_line: "",
    mention_policy: "",
    tone: "",
    topics_to_avoid: "",
    required_hashtags: "",
    max_hashtags: "",
    overrides: Object.fromEntries(
      OVERRIDE_PLATFORMS.map((provider) => [provider, { caption_structure: "", hashtags: "" }]),
    ),
  };
}

function campaignToDraft(campaign: Campaign): Draft {
  const rules = campaign.rules ?? {};
  const hashtagRules = rules.hashtag_rules ?? {};
  return {
    name: campaign.name,
    description: campaign.description ?? "",
    is_default: campaign.is_default,
    platforms: campaign.platforms ?? [],
    caption_structure: rules.caption_structure ?? "",
    title_rules: rules.title_rules ?? "",
    credits_line: rules.credits_line ?? "",
    mention_policy: rules.mention_policy ?? "",
    tone: rules.tone ?? "",
    topics_to_avoid: (rules as Record<string, unknown>).topics_to_avoid as string ?? "",
    required_hashtags: formatHashtagList(hashtagRules.required),
    max_hashtags: hashtagRules.max_count ? String(hashtagRules.max_count) : "",
    overrides: Object.fromEntries(
      OVERRIDE_PLATFORMS.map((provider) => {
        const override = campaign.platform_overrides?.[provider] ?? {};
        return [
          provider,
          {
            caption_structure: override.caption_structure ?? "",
            hashtags: formatHashtagList(override.hashtags),
          },
        ];
      }),
    ),
  };
}

function draftToPayload(draft: Draft): CampaignPayload {
  const hashtagRules: Record<string, unknown> = {};
  const required = parseHashtagInput(draft.required_hashtags);
  if (required.length > 0) hashtagRules.required = required;
  const maxCount = Number.parseInt(draft.max_hashtags, 10);
  if (Number.isFinite(maxCount) && maxCount > 0) hashtagRules.max_count = maxCount;

  const platform_overrides: Record<string, { caption_structure?: string; hashtags?: string[] }> = {};
  for (const provider of OVERRIDE_PLATFORMS) {
    const override = draft.overrides[provider];
    if (!override) continue;
    const hashtags = parseHashtagInput(override.hashtags);
    if (override.caption_structure.trim() || hashtags.length > 0) {
      platform_overrides[provider] = {
        ...(override.caption_structure.trim() ? { caption_structure: override.caption_structure.trim() } : {}),
        ...(hashtags.length > 0 ? { hashtags } : {}),
      };
    }
  }

  const rules: Record<string, unknown> = {};
  if (draft.caption_structure.trim()) rules.caption_structure = draft.caption_structure.trim();
  if (draft.title_rules.trim()) rules.title_rules = draft.title_rules.trim();
  if (draft.credits_line.trim()) rules.credits_line = draft.credits_line.trim();
  if (draft.mention_policy.trim()) rules.mention_policy = draft.mention_policy.trim();
  if (draft.tone.trim()) rules.tone = draft.tone.trim();
  if (draft.topics_to_avoid.trim()) rules.topics_to_avoid = draft.topics_to_avoid.trim();
  if (Object.keys(hashtagRules).length > 0) rules.hashtag_rules = hashtagRules;

  return {
    name: draft.name.trim(),
    description: draft.description.trim() || null,
    is_default: draft.is_default,
    rules,
    platform_overrides,
    platforms: draft.platforms,
  };
}

export default function CampaignsSettingsPage() {
  const t = useTranslations("campaigns");
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<string | null>(null); // null list, "new" or campaign id
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [briefText, setBriefText] = useState("");
  const [isExtracting, setIsExtracting] = useState(false);

  const load = useCallback(async () => {
    try {
      const response = await fetch("/api/campaigns", { cache: "no-store" });
      if (!response.ok) throw new Error(String(response.status));
      const data = await response.json();
      setCampaigns(data.campaigns ?? []);
      setError(null);
    } catch {
      setError(t("list.loadFailed"));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void load();
  }, [load]);

  const startCreate = () => {
    setDraft(emptyDraft());
    setBriefText("");
    setIsExtracting(false);
    setEditingId("new");
  };

  const startEdit = (campaign: Campaign) => {
    setDraft(campaignToDraft(campaign));
    setBriefText("");
    setIsExtracting(false);
    setEditingId(campaign.id);
  };

  const handleExtractBrief = async () => {
    const text = briefText.trim();
    if (!text) return;
    setIsExtracting(true);
    try {
      const response = await fetch("/api/campaigns/extract-rules", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => null);
        throw new Error(detail?.detail || t("form.extractFailed"));
      }
      const data = await response.json();
      const ext = data.extracted;
      if (ext) {
        const extRules = ext.rules || {};
        const extHash = extRules.hashtag_rules || {};
        const extOverrides = ext.platform_overrides || {};

        setDraft((prev) => {
          const nextOverrides = { ...prev.overrides };
          for (const prov of OVERRIDE_PLATFORMS) {
            if (extOverrides[prov]) {
              nextOverrides[prov] = {
                caption_structure:
                  extOverrides[prov].caption_structure ?? nextOverrides[prov]?.caption_structure ?? "",
                hashtags: Array.isArray(extOverrides[prov].hashtags)
                  ? formatHashtagList(extOverrides[prov].hashtags)
                  : nextOverrides[prov]?.hashtags ?? "",
              };
            }
          }
          return {
            ...prev,
            name: ext.name || prev.name,
            description: ext.description ?? prev.description,
            platforms:
              Array.isArray(ext.platforms) && ext.platforms.length > 0
                ? ext.platforms
                : prev.platforms,
            caption_structure: extRules.caption_structure ?? prev.caption_structure,
            title_rules: extRules.title_rules ?? prev.title_rules,
            credits_line: extRules.credits_line ?? prev.credits_line,
            mention_policy: extRules.mention_policy ?? prev.mention_policy,
            tone: extRules.tone ?? prev.tone,
            topics_to_avoid: extRules.topics_to_avoid ?? prev.topics_to_avoid,
            required_hashtags:
              Array.isArray(extHash.required) && extHash.required.length > 0
                ? formatHashtagList(extHash.required)
                : prev.required_hashtags,
            max_hashtags: extHash.max_count ? String(extHash.max_count) : prev.max_hashtags,
            overrides: nextOverrides,
          };
        });
        toast.success(t("form.extractSuccess"));
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t("form.extractFailed"));
    } finally {
      setIsExtracting(false);
    }
  };

  const save = async () => {
    const payload = draftToPayload(draft);
    if (!payload.name) {
      toast.error(t("form.nameRequired"));
      return;
    }
    setSaving(true);
    try {
      const response = await fetch(
        editingId === "new" ? "/api/campaigns" : `/api/campaigns/${editingId}`,
        {
          method: editingId === "new" ? "POST" : "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null);
        throw new Error(detail?.detail || String(response.status));
      }
      toast.success(editingId === "new" ? t("toasts.created") : t("toasts.saved"));
      setEditingId(null);
      await load();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? `${t("toasts.failed")}: ${err.message}` : t("toasts.failed"));
    } finally {
      setSaving(false);
    }
  };

  const setDefault = async (campaign: Campaign) => {
    try {
      const response = await fetch(`/api/campaigns/${campaign.id}/default`, { method: "POST" });
      if (!response.ok) throw new Error(String(response.status));
      toast.success(t("toasts.setDefault"));
      await load();
    } catch {
      toast.error(t("toasts.failed"));
    }
  };

  const remove = async (campaign: Campaign) => {
    if (!window.confirm(t("deleteConfirm", { name: campaign.name }))) return;
    try {
      const response = await fetch(`/api/campaigns/${campaign.id}`, { method: "DELETE" });
      if (!response.ok) throw new Error(String(response.status));
      toast.success(t("toasts.deleted"));
      await load();
    } catch {
      toast.error(t("toasts.failed"));
    }
  };

  const listContent = (() => {
    if (loading) return <Skeleton className="h-40 w-full" />;
    if (error) return <p className="text-sm text-destructive">{error}</p>;
    if (campaigns.length === 0) {
      return (
        <div className="rounded-lg border border-dashed p-8 text-center">
          <Megaphone className="mx-auto mb-3 h-8 w-8 text-muted-foreground" />
          <p className="text-sm font-medium">{t("list.empty")}</p>
          <p className="mt-1 text-sm text-muted-foreground">{t("list.emptyHint")}</p>
        </div>
      );
    }
    return (
      <div className="space-y-3">
        {campaigns.map((campaign) => (
          <div key={campaign.id} className="rounded-lg border p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h3 className="truncate text-sm font-medium">{campaign.name}</h3>
                  {campaign.is_default ? (
                    <Badge variant="secondary" className="gap-1">
                      <Star className="h-3 w-3" />
                      {t("list.defaultBadge")}
                    </Badge>
                  ) : null}
                </div>
                {campaign.description ? (
                  <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">{campaign.description}</p>
                ) : null}
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {campaign.platforms.map((platform) => (
                    <Badge key={platform} variant="outline">
                      {PROVIDER_LABELS[platform as SocialProviderId] ?? platform}
                    </Badge>
                  ))}
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                {!campaign.is_default ? (
                  <Button variant="ghost" size="sm" onClick={() => setDefault(campaign)}>
                    {t("list.setDefault")}
                  </Button>
                ) : null}
                <Button variant="ghost" size="sm" onClick={() => startEdit(campaign)}>
                  {t("list.edit")}
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  className="text-muted-foreground hover:text-destructive"
                  onClick={() => remove(campaign)}
                  aria-label={t("list.delete")}
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </div>
        ))}
      </div>
    );
  })();

  if (editingId !== null) {
    const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
      setDraft((current) => ({ ...current, [key]: value }));

    return (
      <main className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-8 md:py-10">
        <h1 className="text-xl font-semibold">
          {editingId === "new" ? t("form.createTitle") : t("form.editTitle")}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("form.description")}</p>

        <div className="mt-6 space-y-6">
          {/* AI Brief Importer */}
          <div className="rounded-xl border bg-muted/30 p-4 space-y-3">
            <div className="flex items-center gap-2">
              <Sparkles className="size-4 text-brand" />
              <h2 className="text-sm font-semibold">{t("form.importBriefTitle")}</h2>
            </div>
            <p className="text-xs text-muted-foreground">
              {t("form.importBriefDescription")}
            </p>
            <Textarea
              value={briefText}
              onChange={(event) => setBriefText(event.target.value)}
              placeholder={t("form.importBriefPlaceholder")}
              rows={4}
              className="text-xs font-mono"
              disabled={isExtracting}
            />
            <div className="flex justify-end">
              <Button
                type="button"
                size="sm"
                onClick={handleExtractBrief}
                disabled={isExtracting || !briefText.trim()}
                className="gap-1.5"
              >
                {isExtracting ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Sparkles className="size-3.5" />
                )}
                {isExtracting ? t("form.extracting") : t("form.extractButton")}
              </Button>
            </div>
          </div>

          <section>
            <Label htmlFor="campaign-name">{t("form.nameLabel")}</Label>
            <Input
              id="campaign-name"
              value={draft.name}
              maxLength={120}
              onChange={(event) => set("name", event.target.value)}
              placeholder={t("form.namePlaceholder")}
              className="mt-1.5"
            />
          </section>

          <section>
            <Label htmlFor="campaign-description">{t("form.descriptionLabel")}</Label>
            <Input
              id="campaign-description"
              value={draft.description}
              maxLength={500}
              onChange={(event) => set("description", event.target.value)}
              className="mt-1.5"
            />
          </section>

          <section>
            <div className="flex items-center justify-between rounded-lg border p-4">
              <div>
                <p className="text-sm font-medium">{t("form.applyDefault")}</p>
                <p className="mt-0.5 text-sm text-muted-foreground">{t("form.applyDefaultHint")}</p>
              </div>
              <Switch checked={draft.is_default} onCheckedChange={(checked) => set("is_default", checked)} />
            </div>
          </section>

          <section>
            <p className={SECTION_HEADING}>{t("form.platformsLabel")}</p>
            <div className="flex flex-wrap gap-4">
              {CAMPAIGN_PLATFORMS.map((platform) => (
                <label key={platform} className="flex items-center gap-2 text-sm">
                  <Checkbox
                    checked={draft.platforms.includes(platform)}
                    onCheckedChange={(checked) =>
                      set(
                        "platforms",
                        checked
                          ? [...draft.platforms, platform]
                          : draft.platforms.filter((item) => item !== platform),
                      )
                    }
                  />
                  {PROVIDER_LABELS[platform as SocialProviderId] ?? platform}
                </label>
              ))}
            </div>
            <p className="mt-1.5 text-xs text-muted-foreground">{t("form.platformsHint")}</p>
          </section>

          <section>
            <p className={SECTION_HEADING}>{t("form.rulesTitle")}</p>
            <div className="space-y-4">
              <div>
                <Label htmlFor="campaign-structure">{t("form.captionStructureLabel")}</Label>
                <Textarea
                  id="campaign-structure"
                  value={draft.caption_structure}
                  onChange={(event) => set("caption_structure", event.target.value)}
                  placeholder={t("form.captionStructurePlaceholder")}
                  className="mt-1.5 min-h-20"
                />
              </div>
              <div>
                <Label htmlFor="campaign-title-rules">{t("form.titleLabel")}</Label>
                <Input
                  id="campaign-title-rules"
                  value={draft.title_rules}
                  onChange={(event) => set("title_rules", event.target.value)}
                  className="mt-1.5"
                />
              </div>
              <div>
                <Label htmlFor="campaign-credits">{t("form.creditsLabel")}</Label>
                <Input
                  id="campaign-credits"
                  value={draft.credits_line}
                  onChange={(event) => set("credits_line", event.target.value)}
                  placeholder={t("form.creditsPlaceholder")}
                  className="mt-1.5"
                />
              </div>
              <div>
                <Label htmlFor="campaign-mentions">{t("form.mentionLabel")}</Label>
                <Textarea
                  id="campaign-mentions"
                  value={draft.mention_policy}
                  onChange={(event) => set("mention_policy", event.target.value)}
                  placeholder={t("form.mentionPlaceholder")}
                  className="mt-1.5 min-h-16"
                />
                <p className="mt-1 text-xs text-muted-foreground">{t("form.mentionHint")}</p>
              </div>
              <div>
                <Label htmlFor="campaign-tone">{t("form.toneLabel")}</Label>
                <Input
                  id="campaign-tone"
                  value={draft.tone}
                  onChange={(event) => set("tone", event.target.value)}
                  className="mt-1.5"
                />
              </div>
              <div>
                <Label htmlFor="campaign-topics-avoid">{t("form.topicsToAvoidLabel")}</Label>
                <Textarea
                  id="campaign-topics-avoid"
                  value={draft.topics_to_avoid}
                  onChange={(event) => set("topics_to_avoid", event.target.value)}
                  placeholder={t("form.topicsToAvoidPlaceholder")}
                  className="mt-1.5 min-h-16"
                />
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-[2fr_1fr]">
                <div>
                  <Label htmlFor="campaign-hashtags">{t("form.hashtagsLabel")}</Label>
                  <Input
                    id="campaign-hashtags"
                    value={draft.required_hashtags}
                    onChange={(event) => set("required_hashtags", event.target.value)}
                    placeholder={t("form.hashtagsPlaceholder")}
                    className="mt-1.5"
                  />
                </div>
                <div>
                  <Label htmlFor="campaign-max-hashtags">{t("form.maxHashtagsLabel")}</Label>
                  <Input
                    id="campaign-max-hashtags"
                    type="number"
                    min={1}
                    max={30}
                    value={draft.max_hashtags}
                    onChange={(event) => set("max_hashtags", event.target.value)}
                    className="mt-1.5"
                  />
                </div>
              </div>
            </div>
          </section>

          <section>
            <p className={SECTION_HEADING}>{t("form.overridesTitle")}</p>
            <p className="-mt-2 mb-3 text-xs text-muted-foreground">{t("form.overridesHint")}</p>
            <div className="space-y-4">
              {OVERRIDE_PLATFORMS.map((provider) => (
                <div key={provider} className="rounded-lg border p-4">
                  <p className="text-sm font-medium">{PROVIDER_LABELS[provider]}</p>
                  <div className="mt-3 space-y-3">
                    <div>
                      <Label htmlFor={`${provider}-caption`}>{t("form.overrideCaptionLabel")}</Label>
                      <Textarea
                        id={`${provider}-caption`}
                        value={draft.overrides[provider]?.caption_structure ?? ""}
                        onChange={(event) =>
                          set("overrides", {
                            ...draft.overrides,
                            [provider]: {
                              ...draft.overrides[provider],
                              caption_structure: event.target.value,
                            },
                          })
                        }
                        className="mt-1.5 min-h-16"
                      />
                    </div>
                    <div>
                      <Label htmlFor={`${provider}-hashtags`}>{t("form.overrideHashtagsLabel")}</Label>
                      <Input
                        id={`${provider}-hashtags`}
                        value={draft.overrides[provider]?.hashtags ?? ""}
                        onChange={(event) =>
                          set("overrides", {
                            ...draft.overrides,
                            [provider]: {
                              ...draft.overrides[provider],
                              hashtags: event.target.value,
                            },
                          })
                        }
                        placeholder="#tag1 #tag2"
                        className="mt-1.5"
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>

        <div className="mt-8 flex items-center justify-end gap-2">
          <Button variant="ghost" onClick={() => setEditingId(null)} disabled={saving}>
            {t("form.cancel")}
          </Button>
          <Button onClick={save} disabled={saving}>
            {saving ? t("form.saving") : t("form.save")}
          </Button>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-8 md:py-10">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">{t("page.title")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("page.description")}</p>
        </div>
        <Button onClick={startCreate} className="shrink-0">
          <Plus className="h-4 w-4" />
          {t("list.create")}
        </Button>
      </div>

      <section className="mt-8">
        <h2 className={SECTION_HEADING}>{t("page.listHeading")}</h2>
        {listContent}
      </section>
    </main>
  );
}
