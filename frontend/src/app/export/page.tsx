"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import {
  Download,
  Film,
  FolderOpen,
  FolderTree,
  Loader2,
  Megaphone,
  Package,
  Search,
} from "lucide-react";

import { useSession } from "@/lib/auth-client";
import { PageLoading } from "@/components/app/page-state";
import { ClipCover } from "@/components/app/clip-cover";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchGenerations, coverClipUrl, type GenerationSummary } from "@/lib/generations";
import {
  downloadCampaignArchive,
  type CampaignExportStructure,
} from "@/lib/clip-archive";
import { formatSupportMessage, parseApiError } from "@/lib/api-error";
import type { Campaign } from "@/lib/campaigns";
import { cn } from "@/lib/utils";

const STRUCTURE_OPTIONS: Array<{
  id: CampaignExportStructure;
  title: string;
  description: string;
  preview: string;
}> = [
  {
    id: "nested",
    title: "Folder per video",
    description: "Main folder with brief & rules, plus one subfolder per clip.",
    preview: `main-folder/
├── brief-and-rules.txt
├── README.txt
└── 01-clip-title/
    ├── 01-clip-title.mp4
    ├── captions.txt
    ├── hashtags.txt
    └── transcript.txt`,
  },
  {
    id: "grouped",
    title: "Videos & docs",
    description: "Separates video files and caption/hashtag docs into two folders.",
    preview: `main-folder/
├── brief-and-rules.txt
├── videos/
│   └── 01-clip-title.mp4
└── docs/
    ├── 01-clip-title-captions.txt
    └── 01-clip-title-hashtags.txt`,
  },
  {
    id: "flat",
    title: "Flat main folder",
    description: "All videos, captions, hashtags, and brief files side by side.",
    preview: `main-folder/
├── brief-and-rules.txt
├── 01-clip-title.mp4
├── 01-clip-title-captions.txt
└── 01-clip-title-hashtags.txt`,
  },
];

export default function ExportPage() {
  const { data: session, isPending } = useSession();
  const [tasks, setTasks] = useState<GenerationSummary[]>([]);
  const [campaigns, setCampaigns] = useState<Pick<Campaign, "id" | "name">[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [campaignFilter, setCampaignFilter] = useState<string>("all");
  const [structure, setStructure] = useState<CampaignExportStructure>("nested");
  const [folderName, setFolderName] = useState("");
  const [exportingTaskId, setExportingTaskId] = useState<string | null>(null);

  useEffect(() => {
    if (!session?.user?.id) return;
    let cancelled = false;
    setIsLoading(true);
    setError(null);

    Promise.all([
      fetchGenerations(),
      fetch("/api/campaigns", { cache: "no-store" })
        .then(async (res) => (res.ok ? res.json() : { campaigns: [] }))
        .catch(() => ({ campaigns: [] })),
    ])
      .then(([taskList, campaignData]) => {
        if (cancelled) return;
        setTasks(taskList.filter((item) => item.status === "completed" && item.clips_count > 0));
        setCampaigns(Array.isArray(campaignData?.campaigns) ? campaignData.campaigns : []);
      })
      .catch(() => {
        if (!cancelled) setError("Could not load library videos. Please refresh and try again.");
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [session?.user?.id]);

  const campaignNameById = useMemo(
    () => new Map(campaigns.map((c) => [c.id, c.name])),
    [campaigns],
  );

  const visibleTasks = useMemo(() => {
    const q = search.trim().toLowerCase();
    return tasks.filter((task) => {
      if (campaignFilter === "uncategorized" && task.campaign_id) return false;
      if (campaignFilter !== "all" && campaignFilter !== "uncategorized" && task.campaign_id !== campaignFilter) {
        return false;
      }
      if (!q) return true;
      const campName = task.campaign_id ? (campaignNameById.get(task.campaign_id) ?? "") : "";
      return (
        task.source_title.toLowerCase().includes(q) ||
        campName.toLowerCase().includes(q)
      );
    });
  }, [tasks, search, campaignFilter, campaignNameById]);

  const handleExport = async (task: GenerationSummary) => {
    if (exportingTaskId) return;
    setExportingTaskId(task.id);
    try {
      const result = await downloadCampaignArchive({
        taskApiUrl: "/api/tasks",
        taskId: task.id,
        structure,
        folderName: folderName.trim() || undefined,
        fallbackMessage: "Could not prepare export package.",
        readError: async (response) => {
          const parsed = await parseApiError(response, "Could not prepare export package.");
          return formatSupportMessage(parsed);
        },
      });
      toast.success(
        `Exporting ${result.clipCount} clip${result.clipCount === 1 ? "" : "s"} as ${result.filename}`,
      );
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not export videos.");
    } finally {
      setExportingTaskId(null);
    }
  };

  if (isPending) return <PageLoading />;

  if (!session?.user) {
    return (
      <main className="mx-auto flex max-w-2xl flex-col items-center justify-center px-6 py-24 text-center">
        <Package className="size-10 text-muted-foreground" />
        <h1 className="mt-4 text-xl font-semibold">Sign in to export videos</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Download organized packages of your clips, captions, hashtags, and campaign rules.
        </p>
        <Button asChild className="mt-6">
          <Link href="/sign-in">Sign in</Link>
        </Button>
      </main>
    );
  }

  return (
    <main className="mx-auto w-full max-w-6xl space-y-6 px-4 py-6 sm:px-8 md:py-8">
      <header className="space-y-1">
        <div className="flex items-center gap-2">
          <FolderTree className="size-5 text-brand" />
          <h1 className="font-display text-2xl font-bold tracking-tight">Export</h1>
        </div>
        <p className="text-sm text-muted-foreground">
          Download library videos packaged with captions, hashtag sheets, and the original campaign brief and rules.
        </p>
      </header>

      {/* Folder Structure Picker */}
      <section aria-label="Folder structure" className="space-y-3 rounded-2xl border bg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold">Folder structure</h2>
            <p className="text-xs text-muted-foreground">
              Choose how videos, captions, hashtags, and brief files are organized inside your ZIP.
            </p>
          </div>
          <label className="flex items-center gap-2 text-xs">
            <span className="whitespace-nowrap text-muted-foreground">Main folder name</span>
            <Input
              value={folderName}
              onChange={(e) => setFolderName(e.target.value)}
              placeholder="Video title (default)"
              className="h-8 w-52 text-xs"
            />
          </label>
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          {STRUCTURE_OPTIONS.map((option) => {
            const selected = structure === option.id;
            return (
              <button
                key={option.id}
                type="button"
                aria-pressed={selected}
                onClick={() => setStructure(option.id)}
                className={cn(
                  "flex flex-col items-start gap-2 rounded-xl border p-3.5 text-left transition-all",
                  selected
                    ? "border-brand bg-brand/5 ring-1 ring-brand/40"
                    : "bg-background hover:border-foreground/25 hover:bg-muted/30",
                )}
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-foreground">
                    <FolderOpen className={cn("size-3.5", selected ? "text-brand" : "text-muted-foreground")} />
                    {option.title}
                  </span>
                  {selected && (
                    <Badge variant="secondary" className="text-[10px]">
                      Selected
                    </Badge>
                  )}
                </div>
                <p className="text-[11px] leading-snug text-muted-foreground">
                  {option.description}
                </p>
                <pre className="w-full overflow-x-auto rounded-lg border bg-muted/40 p-2 font-mono text-[10px] leading-relaxed text-muted-foreground">
                  {option.preview}
                </pre>
              </button>
            );
          })}
        </div>
      </section>

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative min-w-56 flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search videos or campaigns…"
            className="h-9 pl-9 text-sm"
            aria-label="Search exportable videos"
          />
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="export-campaign-filter" className="text-xs text-muted-foreground">
            Campaign
          </label>
          <select
            id="export-campaign-filter"
            value={campaignFilter}
            onChange={(e) => setCampaignFilter(e.target.value)}
            className="h-9 rounded-md border bg-background px-2.5 text-xs font-medium"
          >
            <option value="all">All campaigns</option>
            <option value="uncategorized">Uncategorized</option>
            {campaigns.map((camp) => (
              <option key={camp.id} value={camp.id}>
                {camp.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Minimal Video List */}
      {error ? (
        <div role="alert" className="rounded-xl border border-destructive/30 bg-destructive/5 p-5 text-sm text-destructive">
          {error}
        </div>
      ) : isLoading ? (
        <div className="space-y-2.5">
          {[1, 2, 3].map((n) => (
            <Skeleton key={n} className="h-20 w-full rounded-xl" />
          ))}
        </div>
      ) : visibleTasks.length === 0 ? (
        <div className="flex flex-col items-center rounded-2xl border border-dashed px-6 py-16 text-center">
          <Film className="size-10 text-muted-foreground/60" />
          <h2 className="mt-3 text-base font-semibold">No videos ready to export</h2>
          <p className="mt-1 max-w-md text-xs text-muted-foreground">
            {tasks.length === 0
              ? "Generate clips from a video first, then return here to download an organized export package."
              : "No completed videos match your search or campaign filter."}
          </p>
        </div>
      ) : (
        <ul className="divide-y rounded-2xl border bg-card">
          {visibleTasks.map((task) => {
            const cover = coverClipUrl(task);
            const campaignName = task.campaign_id
              ? (campaignNameById.get(task.campaign_id) ?? "Campaign")
              : null;
            const isExporting = exportingTaskId === task.id;
            return (
              <li
                key={task.id}
                className="flex flex-wrap items-center justify-between gap-4 px-4 py-3.5 transition-colors hover:bg-muted/20"
              >
                <div className="flex min-w-0 flex-1 items-center gap-3.5">
                  <div className="relative flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-muted">
                    {cover ? (
                      <ClipCover src={cover} className="size-full object-cover" />
                    ) : (
                      <Film className="size-5 text-muted-foreground" />
                    )}
                  </div>

                  <div className="min-w-0 space-y-1">
                    <Link
                      href={`/tasks/${task.id}`}
                      className="block truncate text-sm font-semibold hover:underline"
                    >
                      {task.source_title}
                    </Link>
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <span className="tabular-nums">
                        {task.clips_count} video{task.clips_count === 1 ? "" : "s"}
                      </span>
                      <span aria-hidden>·</span>
                      {campaignName ? (
                        <Badge variant="outline" className="gap-1 px-2 py-0 text-[11px] font-normal">
                          <Megaphone className="size-3 text-muted-foreground" />
                          {campaignName}
                        </Badge>
                      ) : (
                        <span className="text-[11px]">No campaign</span>
                      )}
                    </div>
                  </div>
                </div>

                <Button
                  size="sm"
                  disabled={exportingTaskId !== null}
                  onClick={() => void handleExport(task)}
                  className="shrink-0 gap-1.5"
                >
                  {isExporting ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <Download className="size-4" />
                  )}
                  <span>{isExporting ? "Preparing…" : "Export ZIP"}</span>
                </Button>
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}
