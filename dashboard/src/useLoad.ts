import { useCallback, useEffect, useRef, useState } from "react";

import { problemIn } from "./problem";

const POLL_MS = 2000;

export interface Loaded<T> {
  data?: T;
  error?: string;
}

/**
 * Loads data when a component appears, and again whenever the key changes or it is asked to.
 * Polls for as long as the data says that it is still changing. Reloading ends once it is loaded.
 */
export function useLoad<T>(
  load: (key: string) => Promise<T>,
  key = "",
  isChanging: (data: T) => boolean = never,
): Loaded<T> & { reload: () => Promise<void> } {
  const [latest, setLatest] = useState<Loaded<T> & { key: string }>();
  const [round, setRound] = useState(0);
  const reloaded = useRef<(() => void)[]>([]);
  const reload = useCallback(
    () =>
      new Promise<void>((resolve) => {
        reloaded.current.push(resolve);
        setRound((n) => n + 1);
      }),
    [],
  );

  useEffect(() => {
    let current = true;
    const finish = () => {
      for (const resolve of reloaded.current.splice(0)) resolve();
    };
    load(key).then(
      (data) => {
        if (!current) return;
        setLatest({ key, data });
        finish();
      },
      (error: unknown) => {
        if (!current) return;
        // A failed reload keeps what is already on the page
        setLatest((before) => ({
          key,
          data: before?.key === key ? before.data : undefined,
          error: problemIn(error),
        }));
        finish();
      },
    );
    return () => {
      current = false;
    };
  }, [load, key, round]);

  useEffect(() => {
    if (latest?.key !== key || latest.data === undefined || !isChanging(latest.data)) return;
    const timer = setTimeout(() => void reload(), POLL_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [latest, key, isChanging, reload]);

  // What loaded for an earlier key must not show under this one
  const shown = latest?.key === key ? latest : undefined;
  return { data: shown?.data, error: shown?.error, reload };
}

function never(): boolean {
  return false;
}
