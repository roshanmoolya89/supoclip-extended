"use client";

import { useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  CalendarDays,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Globe,
  GripVertical,
  Info,
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { UploadIntervals, usePresets } from "@/components/upload-intervals";
import { dayAt, distribute, localDate, preview, type Plan } from "@/lib/upload-planner";
import { cn } from "@/lib/utils";
import { ClipCover } from "./clip-cover";
import { getClipUrl } from "@/lib/clip-actions";
import type { WallClip } from "./clip-wall";

function formatDayLabel(isoDate: string): string {
  const parsed = new Date(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return new Intl.DateTimeFormat("en", {
    weekday: "short",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  }).format(parsed);
}

function slotTimeRange(start: string, gap: number, count: number): string {
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(start) || count <= 0) return start || "—";
  if (count === 1) return start;
  const [h, m] = start.split(":").map(Number);
  const endMinutes = h * 60 + m + (count - 1) * gap;
  if (endMinutes >= 1440) return `${start}+`;
  const end = new Date(endMinutes * 60000).toISOString().slice(11, 16);
  return `${start}–${end}`;
}

export function UploadPreview({
  clips,
  titles,
  plan,
  change,
}: {
  clips: WallClip[];
  titles: Record<string, string>;
  plan: Plan | null;
  change: (p: Plan | null) => void;
}) {
  const { presets, failed, reload } = usePresets();
  const [editingIntervals, setEditingIntervals] = useState(false);
  const [dragOverGroup, setDragOverGroup] = useState<number | null>(null);
  const [dragOverCard, setDragOverCard] = useState<string | null>(null);
  const [draggingId, setDraggingId] = useState<string | null>(null);

  const ids = clips.map((c) => c.id);
  const result = plan && preview(plan, ids);
  const slots = plan?.preset.intervals ?? [];
  const totalDays = plan && slots.length ? Math.ceil(plan.groups.length / slots.length) : 0;

  // Compute global 1-based publish sequence index per clip id.
  const sequenceById = new Map<string, number>();
  if (plan) {
    let cursor = 1;
    for (const group of plan.groups) {
      for (const id of group) {
        sequenceById.set(id, cursor++);
      }
    }
  }

  function move(id: string, to: number, position?: number) {
    if (!plan || !ids.includes(id)) return;
    const source = plan.groups.findIndex((g) => g.includes(id));
    if (source < 0) return;
    const groups = plan.groups.map((g) => g.filter((v) => v !== id));
    // Swap when moving the last card out of an interval.
    if (source !== to && !groups[source].length && groups[to].length) {
      groups[source] = groups[to].splice(position ?? groups[to].length - 1, 1);
    }
    groups[to].splice(position ?? groups[to].length, 0, id);
    change({ ...plan, groups });
  }

  function clearDragState() {
    setDragOverGroup(null);
    setDragOverCard(null);
    setDraggingId(null);
  }

  return (
    <section className="space-y-4 rounded-xl border bg-muted/20 p-4 text-sm">
      {/* Preset selector bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <label
            htmlFor="upload-planner-preset"
            className="text-xs font-semibold text-foreground"
          >
            Upload Planner
          </label>
          <select
            id="upload-planner-preset"
            className="h-8 min-w-44 rounded-md border bg-background px-2.5 text-xs font-medium shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            value={plan?.preset.name ?? ""}
            onChange={(e) => {
              const preset = presets?.find((p) => p.name === e.target.value);
              setEditingIntervals(false);
              change(
                preset
                  ? {
                      preset,
                      date: dayAt(localDate(preset.zone), 1),
                      groups: distribute(ids, preset),
                    }
                  : null,
              );
            }}
          >
            <option value="">
              {failed
                ? "Load failed"
                : !presets
                  ? "Loading…"
                  : presets.length
                    ? "Choose preset"
                    : "No saved presets"}
            </option>
            {presets?.map((p) => (
              <option key={p.name} value={p.name}>
                {p.name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1.5">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-8 gap-1.5 px-2.5 text-xs text-muted-foreground hover:text-foreground"
            onClick={reload}
          >
            <RefreshCw className="size-3.5" />
            <span>Refresh presets</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-8 gap-1.5 px-2.5 text-xs"
            asChild
          >
            <Link href="/settings/upload-planner" target="_blank">
              <span>Manage presets</span>
              <ExternalLink className="size-3" />
            </Link>
          </Button>
        </div>
      </div>

      {!plan ? (
        <div className="rounded-lg border border-dashed bg-background/60 px-4 py-6 text-center text-xs text-muted-foreground">
          {failed ? (
            <p>Could not load your saved presets. Refresh presets or try again.</p>
          ) : presets && presets.length === 0 ? (
            <p>
              No upload presets saved yet.{" "}
              <Link
                className="font-medium text-foreground underline underline-offset-2"
                href="/settings/upload-planner"
                target="_blank"
              >
                Create a preset
              </Link>{" "}
              to schedule batches across daily time slots.
            </p>
          ) : (
            <p>
              Select a preset above to distribute your {ids.length} video{ids.length === 1 ? "" : "s"}{" "}
              across daily publishing slots.
            </p>
          )}
        </div>
      ) : (
        <>
          {/* Batch schedule controls */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-background/80 px-3 py-2.5">
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-xs font-medium text-foreground">
                <CalendarDays className="size-3.5 text-muted-foreground" />
                <span>Start date</span>
                <Input
                  type="date"
                  className="h-8 w-40 text-xs tabular-nums"
                  value={plan.date}
                  onChange={(e) => change({ ...plan, date: e.target.value })}
                />
              </label>

              <div className="flex flex-wrap items-center gap-1.5">
                <Badge variant="outline" className="gap-1 text-[11px] font-normal">
                  <Globe className="size-3 text-muted-foreground" />
                  {plan.preset.zone}
                </Badge>
                <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
                  {ids.length} video{ids.length === 1 ? "" : "s"}
                </Badge>
                {totalDays > 0 && (
                  <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
                    {totalDays} day{totalDays === 1 ? "" : "s"}
                  </Badge>
                )}
              </div>
            </div>

            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 gap-1 px-2 text-xs text-muted-foreground hover:text-foreground"
                aria-expanded={editingIntervals}
                onClick={() => setEditingIntervals((prev) => !prev)}
              >
                <SlidersHorizontal className="size-3.5" />
                <span>{editingIntervals ? "Hide times" : "Edit times"}</span>
                {editingIntervals ? (
                  <ChevronUp className="size-3.5" />
                ) : (
                  <ChevronDown className="size-3.5" />
                )}
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-7 gap-1 px-2.5 text-xs"
                onClick={() => change({ ...plan, groups: distribute(ids, plan.preset) })}
              >
                <RotateCcw className="size-3" />
                <span>Reset distribution</span>
              </Button>
            </div>
          </div>

          {/* Collapsible interval times summary / editor */}
          {editingIntervals ? (
            <div className="space-y-2 rounded-lg border bg-background/60 p-3">
              <p className="text-[11px] text-muted-foreground">
                Time adjustments apply only to this batch and do not modify your saved preset.
              </p>
              <UploadIntervals
                preset={plan.preset}
                change={(preset) => change({ ...plan, preset })}
              />
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
              <span className="font-medium text-foreground/80">Slots:</span>
              {slots.map((slot, idx) => (
                <span
                  key={`${slot.name}-${idx}`}
                  className="inline-flex items-center gap-1 rounded-md border bg-background/70 px-2 py-0.5 text-[11px] tabular-nums"
                >
                  <span className="font-medium text-foreground">{slot.name}</span>
                  <span>{slot.start || "—"}</span>
                  <span className="text-muted-foreground/70">+{slot.gap}m</span>
                </span>
              ))}
              <span className="text-[11px] text-muted-foreground/80">
                · Drag clips or use arrows to reorder the sequence.
              </span>
            </div>
          )}

          {result?.error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              <AlertCircle className="mt-0.5 size-3.5 shrink-0" />
              <span>{result.error}</span>
            </div>
          )}

          {/* Day-by-day publish sequence board */}
          {totalDays > 0 && (
            <div className="space-y-3">
              {Array.from({ length: totalDays }, (_, day) => {
                const dayDate = plan.date ? dayAt(plan.date, day) : "";
                const dayGroups = plan.groups.slice(day * slots.length, (day + 1) * slots.length);
                const dayCount = dayGroups.reduce((sum, g) => sum + g.length, 0);
                const overLimit = Boolean(plan.preset.limit && dayCount > plan.preset.limit);

                return (
                  <div key={day} className="space-y-2 rounded-xl border bg-background/70 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="inline-flex items-center rounded-md bg-muted px-2 py-0.5 text-[11px] font-semibold">
                          Day {day + 1}
                        </span>
                        {dayDate && (
                          <strong className="text-xs font-semibold tabular-nums">
                            {dayDate}{" "}
                            <span className="font-normal text-muted-foreground">
                              ({formatDayLabel(dayDate)})
                            </span>
                          </strong>
                        )}
                      </div>
                      <Badge
                        variant={overLimit ? "destructive" : "secondary"}
                        className="text-[10px] tabular-nums"
                      >
                        {plan.preset.limit
                          ? `${dayCount} / ${plan.preset.limit} max`
                          : `${dayCount} video${dayCount === 1 ? "" : "s"}`}
                      </Badge>
                    </div>

                    <div className="flex gap-2.5 overflow-x-auto pb-1">
                      {slots.map((slot, i) => {
                        const g = day * slots.length + i;
                        const group = plan.groups[g] ?? [];
                        const isColumnDropTarget = dragOverGroup === g && dragOverCard === null;

                        return (
                          <div
                            key={i}
                            className={cn(
                              "min-w-56 flex-1 space-y-2 rounded-lg border bg-muted/20 p-2.5 transition-colors",
                              isColumnDropTarget && "border-brand bg-brand/5 ring-1 ring-brand/40",
                              !group.length && "border-dashed border-destructive/40 bg-destructive/5",
                            )}
                            onDragOver={(e) => {
                              e.preventDefault();
                              if (dragOverGroup !== g) setDragOverGroup(g);
                            }}
                            onDragLeave={(e) => {
                              if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                                setDragOverGroup((prev) => (prev === g ? null : prev));
                              }
                            }}
                            onDrop={(e) => {
                              e.preventDefault();
                              const id = e.dataTransfer.getData("text/plain");
                              clearDragState();
                              move(id, g);
                            }}
                          >
                            <div className="flex items-center justify-between gap-2 px-0.5 text-xs">
                              <strong className="font-semibold">
                                {slot.name} · {group.length}
                              </strong>
                              <span className="text-[11px] tabular-nums text-muted-foreground">
                                {slotTimeRange(slot.start, slot.gap, group.length)}
                              </span>
                            </div>

                            {group.length === 0 ? (
                              <div className="rounded-md border border-dashed px-2 py-3 text-center text-[11px] text-muted-foreground">
                                Drop a clip here
                              </div>
                            ) : (
                              <div className="space-y-1.5">
                                {group.map((id, j) => {
                                  const clip = clips.find((c) => c.id === id);
                                  if (!clip) return null;
                                  const title =
                                    titles[id] || clip.hook_title || "Clip " + clip.clip_order;
                                  const seq = sequenceById.get(id);
                                  const time = result?.times.get(id)?.label;
                                  const isDragging = draggingId === id;
                                  const isCardTarget = dragOverCard === id;

                                  return (
                                    <div
                                      key={id}
                                      draggable
                                      className={cn(
                                        "group cursor-grab rounded-lg border bg-background p-2 text-xs shadow-2xs transition-all active:cursor-grabbing hover:border-foreground/30",
                                        isDragging && "opacity-50",
                                        isCardTarget && "border-brand ring-1 ring-brand/50",
                                      )}
                                      onDragStart={(e) => {
                                        e.dataTransfer.setData("text/plain", id);
                                        setDraggingId(id);
                                      }}
                                      onDragEnd={clearDragState}
                                      onDragOver={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        if (dragOverCard !== id) setDragOverCard(id);
                                        if (dragOverGroup !== g) setDragOverGroup(g);
                                      }}
                                      onDrop={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        const draggedId = e.dataTransfer.getData("text/plain");
                                        clearDragState();
                                        move(draggedId, g, j);
                                      }}
                                    >
                                      <div className="flex items-center gap-2">
                                        <GripVertical
                                          className="size-3.5 shrink-0 text-muted-foreground/50 group-hover:text-muted-foreground"
                                          aria-hidden
                                        />
                                        <div className="relative size-10 shrink-0 overflow-hidden rounded-md bg-stone-900">
                                          <ClipCover
                                            src={getClipUrl(clip.video_url, clip.filename)}
                                            className="size-full object-cover"
                                          />
                                          {seq !== undefined && (
                                            <span className="absolute left-0.5 top-0.5 rounded bg-black/75 px-1 text-[9px] font-semibold tabular-nums text-white">
                                              #{seq}
                                            </span>
                                          )}
                                        </div>
                                        <span
                                          className="min-w-0 flex-1 truncate font-medium"
                                          title={title}
                                        >
                                          {title}
                                        </span>
                                      </div>

                                      <div className="mt-2 flex items-center justify-between gap-2 pl-5">
                                        <span className="inline-flex items-center gap-1 rounded bg-muted px-1.5 py-0.5 text-[11px] font-semibold tabular-nums">
                                          <Clock className="size-3 text-muted-foreground" />
                                          {time ?? "—"}
                                        </span>
                                        <div className="flex items-center gap-0.5">
                                          <button
                                            type="button"
                                            aria-label={"Move earlier " + title}
                                            disabled={!j && !g}
                                            className="inline-flex size-6 items-center justify-center rounded border bg-background text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-35"
                                            onClick={() => (j ? move(id, g, j - 1) : move(id, g - 1))}
                                          >
                                            <ArrowUp className="size-3" />
                                          </button>
                                          <button
                                            type="button"
                                            aria-label={"Move later " + title}
                                            disabled={
                                              j === group.length - 1 && g === plan.groups.length - 1
                                            }
                                            className="inline-flex size-6 items-center justify-center rounded border bg-background text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-35"
                                            onClick={() =>
                                              j < group.length - 1
                                                ? move(id, g, j + 1)
                                                : move(id, g + 1, 0)
                                            }
                                          >
                                            <ArrowDown className="size-3" />
                                          </button>
                                        </div>
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Handoff notice */}
          <div className="flex items-start gap-2 rounded-lg border bg-background/60 px-3 py-2 text-[11px] text-muted-foreground">
            <Info className="mt-0.5 size-3.5 shrink-0" />
            <p>
              Uploads start now. Keep workers running until all clips show “Scheduled on YouTube”.
              YouTube makes them public at the times above. Moving the last clip in an interval
              swaps it with the target. Manage later changes in YouTube Studio.
            </p>
          </div>
        </>
      )}
    </section>
  );
}
