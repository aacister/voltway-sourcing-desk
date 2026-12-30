import type { ReactNode } from "react";

import type { Loaded } from "../useLoad";
import { Problem } from "./Problem";

interface Props<T> {
  loaded: Loaded<T>;
  children: (data: T) => ReactNode;
}

/** Shows data once it has loaded, and what went wrong if the latest load failed. */
export function Loading<T>({ loaded: { data, error }, children }: Props<T>) {
  return (
    <>
      <Problem text={error} />
      {data !== undefined && children(data)}
      {data === undefined && error === undefined && <p className="quiet">Loading...</p>}
    </>
  );
}
