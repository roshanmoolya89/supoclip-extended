"use client";

import { useState } from "react";
import { Info, Loader2, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";

interface GenerateMoreClipsDialogProps {
  taskId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onClipsAdded: () => Promise<void> | void;
}

export function GenerateMoreClipsDialog({
  taskId,
  open,
  onOpenChange,
  onClipsAdded,
}: GenerateMoreClipsDialogProps) {
  const t = useTranslations("task");
  const [instructions, setInstructions] = useState("");
  const [loading, setLoading] = useState(false);
  const [declinedReason, setDeclinedReason] = useState<string | null>(null);

  const handleOpenChange = (nextOpen: boolean) => {
    if (!nextOpen) {
      setDeclinedReason(null);
      setInstructions("");
    }
    onOpenChange(nextOpen);
  };

  const handleGenerate = async () => {
    setLoading(true);
    setDeclinedReason(null);
    try {
      const res = await fetch(`/api/tasks/${taskId}/generate-more-clips`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          instructions: instructions.trim() || undefined,
        }),
      });

      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData?.detail || t("errors.action"));
      }

      const data = await res.json();
      if (data?.can_generate && data?.clips_added > 0) {
        toast.success(
          t("generatedMoreSuccess", { count: data.clips_added })
        );
        await onClipsAdded();
        handleOpenChange(false);
      } else {
        setDeclinedReason(
          data?.reason || t("errors.action")
        );
      }
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : t("errors.action")
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <div className="flex items-center gap-2">
            <div className="flex size-8 items-center justify-center rounded-lg bg-brand/10 text-brand">
              <Sparkles className="size-4" />
            </div>
            <DialogTitle className="text-base font-bold">
              {t("generateMoreDialogTitle")}
            </DialogTitle>
          </div>
          <DialogDescription className="text-xs text-muted-foreground pt-1.5 leading-relaxed">
            {t("generateMoreDialogDescription")}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {declinedReason ? (
            <div
              role="alert"
              className="rounded-xl border border-amber-500/20 bg-amber-500/10 p-4 text-amber-950 dark:text-amber-100"
            >
              <div className="flex items-start gap-3">
                <Info className="mt-0.5 size-5 shrink-0 text-amber-600 dark:text-amber-400" />
                <div className="space-y-1">
                  <p className="text-sm font-semibold">
                    {t("noMoreClipsTitle")}
                  </p>
                  <p className="text-xs leading-relaxed opacity-90">
                    {declinedReason}
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-1.5">
              <label
                htmlFor="more-clips-instructions"
                className="text-xs font-medium text-foreground"
              >
                {t("generateMorePromptLabel")}
              </label>
              <Textarea
                id="more-clips-instructions"
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
                placeholder={t("generateMorePromptPlaceholder")}
                className="min-h-[85px] resize-none text-xs leading-relaxed"
                disabled={loading}
              />
            </div>
          )}
        </div>

        <DialogFooter className="gap-2 sm:gap-0">
          {declinedReason ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => handleOpenChange(false)}
            >
              {t("cancel")}
            </Button>
          ) : (
            <>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => handleOpenChange(false)}
                disabled={loading}
              >
                {t("cancel")}
              </Button>
              <Button
                type="button"
                size="sm"
                onClick={handleGenerate}
                disabled={loading}
                className="gap-1.5"
              >
                {loading ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    <span>{t("analyzingForClips")}</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="size-4" />
                    <span>{t("checkAndGenerate")}</span>
                  </>
                )}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
