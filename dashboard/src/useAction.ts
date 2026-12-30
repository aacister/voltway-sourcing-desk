import { useState } from "react";

import { problemIn } from "./problem";

/**
 * Runs an action for a button, and says when it is busy and what went wrong.
 * Reloads the page's data either way: an action may have worked even if its answer was lost.
 */
export function useAction(act: () => Promise<void>, reload: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  async function run() {
    setBusy(true);
    setProblem(undefined);
    try {
      await act();
    } catch (error) {
      setProblem(problemIn(error));
    }
    await reload();
    setBusy(false);
  }

  return { run: () => void run(), busy, problem };
}
