"use client";

import { useEffect, useMemo, useState } from "react";

import { formatSupportMessage, parseApiError } from "@/lib/api-error";
import { parseSourcePreflight, type SourcePreflight } from "@/lib/source-parts";

type Check =
  | { status: "checking" }
  | { status: "verified"; source: SourcePreflight }
  | { status: "error"; message?: string; retryable: boolean };

const TYPING_DELAY_MS = 500;

export function useSourcePreflight(url: string | null, userId?: string) {
  const target = useMemo(() => ({ url, userId }), [url, userId]);
  const [result, setResult] = useState<{ target: typeof target; check: Check } | null>(null);
  const [immediate, setImmediate] = useState<{ url: string } | null>(null);
  const request = immediate?.url === url ? immediate : null;
  const check = result?.target === target ? result.check : null;

  useEffect(() => {
    if (!target.url || !target.userId) return;
    const controller = new AbortController();
    const update = (check: Check) => {
      if (!controller.signal.aborted) setResult({ target, check });
    };
    const verify = async () => {
      update({ status: "checking" });
      try {
        const response = await fetch("/api/tasks/source-preflight", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: target.url }),
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) {
          const error = await parseApiError(response, "");
          update({
            status: "error",
            message: error.message ? formatSupportMessage(error) : undefined,
            retryable: response.status >= 500 || response.status === 429
              || error.code === "VIDEO_DURATION_UNAVAILABLE" || error.code === "VIDEO_RECORDING_IN_PROGRESS",
          });
          return;
        }
        const source = parseSourcePreflight(await response.json());
        if (!source) throw new Error("Invalid source metadata");
        update({ status: "verified", source });
      } catch {
        update({ status: "error", retryable: true });
      }
    };
    const timer = window.setTimeout(() => { void verify(); }, request ? 0 : TYPING_DELAY_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [request, target]);

  function checkNow(value: string, retry = false) {
    if (!retry && value === url && check) return;
    setImmediate((current) => !retry && current?.url === value ? current : { url: value });
  }

  return { check, checkNow };
}
