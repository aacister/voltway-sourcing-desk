import { Play } from "lucide-react";
import { useState } from "react";

import { type Contestant, startEvaluation, type TestSet } from "../api";
import { CONTESTANTS, SETS } from "../evaluations";
import { useAction } from "../useAction";
import { Choice } from "./Choice";
import { Field } from "./Field";
import { Problem } from "./Problem";

const USUAL_LIMITS: Record<TestSet, string> = {
  evaluation: "1.00",
  held_out: "1.00",
  awards: "2.00",
};
const MOST = 10;
const ABOUT: Record<Contestant, string> = {
  agents: "The agents, the suppliers' wording and the judge call real models, which costs money.",
  baseline: "The baseline splits the difference by rule. Only the suppliers' wording costs money.",
};
const ABOUT_AWARDS =
  "Nobody negotiates. The agents advise on 8 awards whose offers are fixed, 8 times in each of " +
  "three ways: the analyst alone, the analyst asked 3 times, and the analyst with a review. This " +
  "calls real models and costs about $1. If it reaches its limit, it stops short.";

/** Starts an evaluation of the agents or the baseline on one of the sets. */
export function StartEvaluation({ reload }: { reload: () => Promise<void> }) {
  const [contestant, setContestant] = useState<Contestant>("baseline");
  const [set, setSet] = useState<TestSet>("evaluation");
  const [limit, setLimit] = useState(USUAL_LIMITS.evaluation);
  const isOfAwards = set === "awards";
  const isReady = Number(limit) > 0 && Number(limit) <= MOST;
  const { run, busy, problem } = useAction(
    () =>
      startEvaluation({
        set,
        contestant: isOfAwards ? "agents" : contestant,
        spending_limit_usd: limit,
      }),
    reload,
  );
  return (
    <section className="panel" aria-labelledby="start">
      <h2 id="start">Start an evaluation</h2>
      <div className="fields">
        {!isOfAwards && (
          <Choice
            label="Who negotiates"
            options={CONTESTANTS}
            value={contestant}
            choose={setContestant}
          />
        )}
        <Choice
          label="Test events"
          options={SETS}
          value={set}
          choose={(chosen) => {
            setSet(chosen);
            setLimit(USUAL_LIMITS[chosen]);
          }}
        />
        <Field
          label={`Spending limit, up to $${String(MOST)}`}
          type="number"
          step="0.01"
          value={limit}
          onChange={setLimit}
        />
      </div>
      <p className="quiet">
        {isOfAwards ? ABOUT_AWARDS : ABOUT[contestant]}
        {set === "held_out" && " The held-out set shows scores only, never its messages."}
      </p>
      <Problem text={problem} />
      <div className="actions">
        <button type="button" disabled={busy || !isReady} onClick={run}>
          <Play aria-hidden /> Start evaluation
        </button>
      </div>
    </section>
  );
}
