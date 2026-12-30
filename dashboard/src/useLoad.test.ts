import { renderHook, waitFor } from "@testing-library/react";
import { expect, it } from "vitest";

import { useLoad } from "./useLoad";

it("returns the data, or what went wrong", async () => {
  const load = (key: string) =>
    key === "bad" ? Promise.reject(new Error("No such thing.")) : Promise.resolve(`data ${key}`);
  const { result, rerender } = renderHook(({ key }) => useLoad(load, key), {
    initialProps: { key: "a" },
  });
  expect(result.current).toEqual({});
  await waitFor(() => {
    expect(result.current).toEqual({ data: "data a" });
  });
  rerender({ key: "bad" });
  expect(result.current).toEqual({});
  await waitFor(() => {
    expect(result.current).toEqual({ error: "No such thing." });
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
    expect(result.current).toEqual({ data: "new data" });
  });
  replies.get("old")?.("old data");
  await Promise.resolve();
  expect(result.current).toEqual({ data: "new data" });
});
