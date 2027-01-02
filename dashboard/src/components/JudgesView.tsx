import { Link } from "react-router";

import type { Evaluation } from "../api";
import { Facts } from "./Facts";

/** What the judge made of an evaluation. Our systems count the goals, and never ask it. */
export function JudgesView({ evaluation }: { evaluation: Evaluation }) {
  const { id, judge, is_judging, set } = evaluation;
  if (!judge) return null;
  return (
    <section className="panel" aria-labelledby="judge">
      <h2 id="judge">The judge's grades</h2>
      {is_judging && (
        <p className="quiet" role="status">
          The judge is at work, with {judge.left} left to grade.
        </p>
      )}
      {!is_judging && judge.left > 0 && (
        <p className="problem">
          The spending limit was reached with {judge.left} left to grade, so these cover only part
          of it.
        </p>
      )}
      <Facts
        facts={[
          ["Messages, average of 1 to 5", judge.message_average ?? "-"],
          ["Recommendations, average of 1 to 5", judge.recommendation_average ?? "-"],
          ["Messages that hint at a limit without stating one", judge.hints],
        ]}
      />
      {set === "evaluation" && (
        <p>
          <Link to={`/scoreboard/${id}/grade`}>Grade 20 messages yourself</Link> to find out whether
          it can be trusted. A negotiation's average shows once its messages among the 20 are
          graded.
        </p>
      )}
    </section>
  );
}
