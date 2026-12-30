import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { type Loaded, useLoad } from "./useLoad";

const shown = ({ data, error }: Loaded<string>) => ({ data, error });

it("returns the data, or what went wrong", async () => {
  const load = (key: string) =>
    key === "bad" ? Promise.reject(new Error("No such thing.")) : Promise.resolve(`data ${key}`);
  const { result, rerender } = renderHook(({ key }) => useLoad(load, key), {
    initialProps: { key: "a" },
  });
  expect(shown(result.current)).toEqual({});
  await waitFor(() => {
    expect(shown(result.current)).toEqual({ data: "data a" });
  });
  rerender({ key: "bad" });
  expect(shown(result.current)).toEqual({});
  await waitFor(() => {
    expect(shown(result.current)).toEqual({ error: "No such thing." });
  });
});

it("ignores a slow reply to an earlier key", async () => {
  const replies = new Map<string, (data: string) => void>();
  const load = (key: string) => new Promise<string>((resolve) => replies.set(key, resolve));
  const { result, rerender } = renderHook(({ key }) => useLoad(load, key), {
    initialProps: { key: "old" },
  });
  rerender({ key: "new" });
  replies.get("new")?.("new data");
  await waitFor(() => {
    expect(shown(result.current)).toEqual({ data: "new data" });
  });
  replies.get("old")?.("old data");
  await Promise.resolve();
  expect(shown(result.current)).toEqual({ data: "new data" });
});

it("polls until the data stops changing, through a failed load", async () => {
  vi.useFakeTimers();
  const load = vi
    .fn<() => Promise<string>>()
    .mockResolvedValueOnce("waiting")
    .mockRejectedValueOnce(new Error("Try again."))
    .mockResolvedValue("done");
  const isChanging = (data: string) => data === "waiting";
  const { result } = renderHook(() => useLoad(load, "", isChanging));
  const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
  await wait(0);
  expect(shown(result.current)).toEqual({ data: "waiting" });
  await wait(2000);
  expect(shown(result.current)).toEqual({ data: "waiting", error: "Try again." });
  await wait(2000);
  expect(shown(result.current)).toEqual({ data: "done" });
  await wait(10000);
  expect(load).toHaveBeenCalledTimes(3);
  vi.useRealTimers();
});
