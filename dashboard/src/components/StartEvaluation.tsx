import { Play } from "lucide-react";
import { useState } from "react";

import { type Contestant, startEvaluation, type TestSet } from "../api";
import { CONTESTANTS, SETS } from "../evaluations";
import { useAction } from "../useAction";
import { Choice } from "./Choice";
import { Field } from "./Field";
import { Problem } from "./Problem";

const USUAL_LIMIT = "1.00";
const MOST = 10;

/** Starts an evaluation of the agents or the baseline on one of the sets. */
export function StartEvaluation({ reload }: { reload: () => Promise<void> }) {
  const [contestant, setContestant] = useState<Contestant>("baseline");
  const [set, setSet] = useState<TestSet>("evaluation");
  const [limit, setLimit] = useState(USUAL_LIMIT);
  const isPaid = contestant === "agents";
  const isReady = !isPaid || (Number(limit) > 0 && Number(limit) <= MOST);
  const { run, busy, problem } = useAction(
    () => startEvaluation({ set, contestant, ...(isPaid && { spending_limit_usd: limit }) }),
    reload,
  );
  return (
    <section className="panel" aria-labelledby="start">
      <h2 id="start">Start an evaluation</h2>
      <div className="fields">
        <Choice
          label="Who negotiates"
          options={CONTESTANTS}
          value={contestant}
          choose={setContestant}
        />
        <Choice label="Test events" options={SETS} value={set} choose={setSet} />
        {isPaid && (
          <Field
            label={`Spending limit, up to $${String(MOST)}`}
            type="number"
            step="0.01"
            value={limit}
            onChange={setLimit}
          />
        )}
      </div>
      <p className="quiet">
        {isPaid
          ? "The agents call real models, which costs money."
          : "The baseline splits the difference by rule. It uses no model, so it is free."}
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
