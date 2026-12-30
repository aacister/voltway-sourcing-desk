import { useEffect, useState } from "react";

export interface Loaded<T> {
  data?: T;
  error?: string;
}

/** Loads data when a component appears, and again whenever the key changes. */
export function useLoad<T>(load: (key: string) => Promise<T>, key = ""): Loaded<T> {
  const [latest, setLatest] = useState<Loaded<T> & { key: string }>();

  useEffect(() => {
    let current = true;
    load(key).then(
      (data) => {
        if (current) setLatest({ key, data });
      },
      (error: unknown) => {
        if (current)
          setLatest({ key, error: error instanceof Error ? error.message : String(error) });
      },
    );
    return () => {
      current = false;
    };
  }, [load, key]);

  // What loaded for an earlier key must not show under this one
  return latest?.key === key ? { data: latest.data, error: latest.error } : {};
}
