import { useEffect } from "react";

import {
  type AdviceComparison as Comparison,
  type AwardKind,
  type AwardScore,
  type Evaluation,
  getAdviceComparison,
  type Way,
  type WayScore,
} from "../api";
import { WAYS } from "../evaluations";
import { formatCost, formatShare } from "../format";
import { useLoad } from "../useLoad";
import { Loading } from "./Loading";
import { type Column, Table } from "./Table";

const KINDS: Record<AwardKind, string> = {
  close: "Close awards, within 2%",
  clear: "Clear awards",
  risky: "Awards where the cheapest supplier is risky",
};
const EVERY_WAY = Object.keys(WAYS) as Way[];

const WAY_COLUMNS: Column<[way: Way, score: WayScore]>[] = [
  { heading: "Way of advising", cell: ([way]) => WAYS[way] },
  {
    heading: "Same advice each time",
    numeric: true,
    cell: ([, s]) => formatShare(s.consistency),
  },
  {
    heading: "Lowest total cost",
    numeric: true,
    cell: ([, s]) => `${String(s.right)} of ${String(s.tries)}`,
  },
  { heading: "Judge, 1 to 5", numeric: true, cell: ([, s]) => s.judge_average ?? "-" },
  {
    heading: "Cost of each",
    numeric: true,
    cell: ([, s]) => formatCost(s.cost_usd),
  },
  {
    heading: "Time of each",
    numeric: true,
    cell: ([, s]) => `${String(s.seconds)} s`,
  },
];

const AWARD_COLUMNS: Column<AwardScore>[] = [
  { heading: "Award", cell: (a) => a.title },
  { heading: "Lowest total cost", cell: (a) => a.first },
  { heading: "Second", cell: (a) => a.second },
  { heading: "Gap", numeric: true, cell: (a) => `${a.gap_pct}%` },
  ...EVERY_WAY.map((way): Column<AwardScore> => ({
    heading: WAYS[way],
    cell: (a) => votesOf(a.advised[way]),
  })),
];

/** Three ways of advising on the same fixed awards, by kind of award and on each one. */
export function AdviceComparison({ evaluation }: { evaluation: Evaluation }) {
  const { reload, ...loaded } = useLoad(getAdviceComparison, evaluation.id);
  const left = evaluation.judge?.left ?? 0;
  useEffect(() => {
    void reload(); // The judge has graded more
  }, [left, reload]);
  return (
    <Loading loaded={loaded}>
      {(comparison) =>
        comparison.awards.length === 0 ? (
          <p className="quiet">No try was finished before it ended.</p>
        ) : (
          <Compared comparison={comparison} left={left} />
        )
      }
    </Loading>
  );
}

function Compared({ comparison, left }: { comparison: Comparison; left: number }) {
  const kinds = (Object.keys(KINDS) as AwardKind[]).flatMap((kind) => {
    const ways = comparison.by_kind[kind];
    return ways ? [{ kind, ways }] : [];
  });
  return (
    <>
      {kinds.map(({ kind, ways }) => (
        <section key={kind} className="panel" aria-labelledby={kind}>
          <h2 id={kind}>{KINDS[kind]}</h2>
          <Table
            label={KINDS[kind]}
            columns={WAY_COLUMNS}
            rows={EVERY_WAY.map((way): [Way, WayScore] => [way, ways[way]])}
            rowKey={([way]) => way}
          />
        </section>
      ))}
      <section className="panel" aria-labelledby="each">
        <h2 id="each">Each award, and how often each supplier was advised</h2>
        <Table
          label="Each award"
          columns={AWARD_COLUMNS}
          rows={comparison.awards}
          rowKey={(award) => award.id}
        />
        <p className="quiet">
          All three ways of a try start from the same answer. {comparison.shared_views} of{" "}
          {comparison.reviews} reviews reached a shared view. Without one, the analyst's advice
          stands. The judge grades the first 3 tries of each award, and its own cost isn't counted.
          {comparison.left_out > 0 &&
            ` ${String(comparison.left_out)} unfinished tries are left out.`}
          {left > 0 && ` It has ${String(left)} left to grade.`}
        </p>
      </section>
    </>
  );
}

function votesOf(advised: Record<string, number>): string {
  return Object.entries(advised)
    .map(([supplier, times]) => `${supplier} ${String(times)}`)
    .join(", ");
}
