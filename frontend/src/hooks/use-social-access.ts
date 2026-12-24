"use client";

import { useSyncExternalStore } from "react";

/** True only when this server explicitly grants social publishing. Missing or false stays hidden. */
export function isSocialPublishingEnabled(data: { enabled?: boolean } | null | undefined) {
  return data?.enabled === true;
}

// The shell and its pages share one request and one retry schedule.
const listeners = new Set<() => void>();
let snapshot: boolean | null = null;
let retry: number | undefined;
let controller: AbortController | undefined;

async function checkAccess(signal: AbortSignal, delay = 2000) {
  let access: boolean | null = null;
  try {
    const response = await fetch("/api/social/providers", { cache: "no-store", signal });
    if (response.ok) {
      access = isSocialPublishingEnabled(await response.json());
    } else if (response.status < 500 && response.status !== 408 && response.status !== 429) {
      access = false;
    }
  } catch {
    // A network failure or incomplete response is not an access decision.
  }
  if (signal.aborted) return;
  if (access === null) {
    retry = window.setTimeout(() => checkAccess(signal, Math.min(delay * 2, 60000)), delay);
    return;
  }
  snapshot = access;
  for (const notify of listeners) notify();
}

function subscribe(notify: () => void) {
  listeners.add(notify);
  if (listeners.size === 1) {
    controller = new AbortController();
    void checkAccess(controller.signal);
  }
  return () => {
    listeners.delete(notify);
    if (!listeners.size) {
      controller?.abort();
      controller = undefined;
      window.clearTimeout(retry);
      snapshot = null;
    }
  };
}

const disabled = () => () => {};
const getSnapshot = () => snapshot;
const unavailable = () => null;

/** Whether social publishing is available to the signed-in user (null while loading). */
export function useSocialAccess(enabled = true) {
  return useSyncExternalStore(
    enabled ? subscribe : disabled,
    enabled ? getSnapshot : unavailable,
    unavailable,
  );
}
