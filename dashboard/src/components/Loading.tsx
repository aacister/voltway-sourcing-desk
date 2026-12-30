import type { ReactNode } from "react";

import type { Loaded } from "../useLoad";

interface Props<T> {
  loaded: Loaded<T>;
  children: (data: T) => ReactNode;
}

/** Shows data once it has loaded, or what went wrong. */
export function Loading<T>({ loaded, children }: Props<T>) {
  if (loaded.error !== undefined)
    return (
      <p role="alert" className="problem">
        {loaded.error}
      </p>
    );
  if (loaded.data === undefined) return <p className="quiet">Loading...</p>;
  return children(loaded.data);
}
