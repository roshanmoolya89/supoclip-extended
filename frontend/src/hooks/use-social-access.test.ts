import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { isSocialPublishingEnabled, useSocialAccess } from "./use-social-access";

describe("isSocialPublishingEnabled", () => {
  it("stays hidden unless the server explicitly grants access", () => {
    expect(isSocialPublishingEnabled({ enabled: true })).toBe(true);
    expect(isSocialPublishingEnabled({ enabled: false })).toBe(false);
    expect(isSocialPublishingEnabled({})).toBe(false);
    expect(isSocialPublishingEnabled(null)).toBe(false);
    expect(isSocialPublishingEnabled(undefined)).toBe(false);
  });
});

describe("useSocialAccess", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("shares the first check and recovers after a temporary outage", async () => {
    vi.useFakeTimers();
    const request = vi.fn()
      .mockResolvedValueOnce(new Response(null, { status: 503 }))
      .mockRejectedValueOnce(new TypeError("offline"))
      .mockResolvedValueOnce(Response.json({ enabled: true }));
    vi.stubGlobal("fetch", request);
    const { result, unmount } = renderHook(() => [useSocialAccess(), useSocialAccess()]);
    await act(() => vi.advanceTimersByTimeAsync(0));
    expect(result.current).toEqual([null, null]);
    expect(request).toHaveBeenCalledTimes(1);
    await act(() => vi.advanceTimersByTimeAsync(6000));
    expect(result.current).toEqual([true, true]);
    expect(request).toHaveBeenCalledTimes(3);
    unmount();
  });

  it("cancels retries when the last consumer leaves", async () => {
    vi.useFakeTimers();
    const request = vi.fn().mockRejectedValue(new TypeError("offline"));
    vi.stubGlobal("fetch", request);
    const { unmount } = renderHook(() => useSocialAccess());
    await act(() => vi.advanceTimersByTimeAsync(0));
    unmount();
    await vi.advanceTimersByTimeAsync(60000);
    expect(request).toHaveBeenCalledTimes(1);
  });

  it("does not retry an explicit denial", async () => {
    vi.useFakeTimers();
    const request = vi.fn().mockResolvedValue(Response.json({ enabled: false }));
    vi.stubGlobal("fetch", request);
    const { result, unmount } = renderHook(() => useSocialAccess());
    await act(() => vi.advanceTimersByTimeAsync(60000));
    expect(result.current).toBe(false);
    expect(request).toHaveBeenCalledTimes(1);
    unmount();
  });
});
