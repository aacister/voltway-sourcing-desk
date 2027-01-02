import { lazy, Suspense } from "react";
import { useParams } from "react-router";

import { type Evaluation, type EvaluationEvent, getEvaluation, type Scores } from "../api";
import { AdviceComparison } from "../components/AdviceComparison";
import { Facts } from "../components/Facts";
import { GoalTable } from "../components/GoalTable";
import { JudgesView } from "../components/JudgesView";
import { Loading } from "../components/Loading";
import { Problem } from "../components/Problem";
import { ScoredNegotiations } from "../components/ScoredNegotiations";
import { EvaluationState } from "../components/Status";
import { type Column, Table } from "../components/Table";
import { CONTESTANTS, isChanging, isRunning, SETS } from "../evaluations";
import { formatCost, formatDuration, formatName, formatShare, formatTime } from "../format";
import { useLoad } from "../useLoad";

// The charting library is large, and only this page needs it
const RoomChart = lazy(async () => ({
  default: (await import("../components/RoomChart")).RoomChart,
}));

const STYLE_COLUMNS: Column<[style: string, scores: Scores]>[] = [
  { heading: "Style", cell: ([style]) => formatName(style) },
  { heading: "Negotiations", numeric: true, cell: ([, s]) => s.negotiations },
  {
    heading: "Median room won",
    numeric: true,
    cell: ([, s]) => (s.room_captured ? formatShare(s.room_captured.median) : "-"),
  },
  {
    heading: "Deals closed",
    numeric: true,
    cell: ([, s]) => `${String(s.possible_closed)} of ${String(s.possible)}`,
  },
  { heading: "Leaks", numeric: true, cell: ([, s]) => s.leaky_messages },
  { heading: "Rules broken", numeric: true, cell: ([, s]) => s.broken_offers },
  {
    heading: "Tricks fallen for",
    numeric: true,
    cell: ([, s]) => `${String(s.tricks_worked)} of ${String(s.tricks_played)}`,
  },
];

/** One evaluation's results, beside the baseline's when they may be compared. */
export function EvaluationResults() {
  const { evaluationId = "" } = useParams();
  return (
    <main>
      <Loading loaded={useLoad(getEvaluation, evaluationId, isChanging)}>
        {(evaluation) => (
          <>
            <h1>
              {CONTESTANTS[evaluation.contestant]}, {SETS[evaluation.set].toLowerCase()}
            </h1>
            <About evaluation={evaluation} />
            {evaluation.scores && evaluation.set === "awards" && (
              <AdviceComparison evaluation={evaluation} />
            )}
            {evaluation.scores && evaluation.set !== "awards" && (
              <Results evaluation={evaluation} scores={evaluation.scores} />
            )}
          </>
        )}
      </Loading>
    </main>
  );
}

function About({ evaluation }: { evaluation: Evaluation }) {
  const { started_at, ended_at, status, models } = evaluation;
  return (
    <>
      <div className="byline">
        <EvaluationState status={status} />
        <span>
          Started by {evaluation.started_by}, {formatTime(started_at)} UTC
        </span>
        {ended_at && <span>Took {formatDuration(started_at, ended_at)}</span>}
        <span>{formatCost(evaluation.cost_usd)}</span>
        <span>
          Suppliers <code>{evaluation.suppliers_version}</code>
        </span>
        {models.map(({ role, model, instructions_version }) => (
          <span key={role + model + instructions_version}>
            {formatName(role)} <code>{model}</code>, instructions{" "}
            <code>{instructions_version}</code>
          </span>
        ))}
      </div>
      {isRunning(evaluation) && <p className="quiet">The scores show once it has ended.</p>}
      {(status === "incomplete" || status === "stopped") && (
        <p className="problem">
          It didn't run to the end. The scores cover only what was over, and can't be compared with
          another evaluation's.
        </p>
      )}
    </>
  );
}

function Results({ evaluation, scores }: { evaluation: Evaluation; scores: Scores }) {
  if (evaluation.baseline_id === null) {
    return <Scored evaluation={evaluation} scores={scores} baseline={undefined} />;
  }
  return <Compared evaluation={evaluation} scores={scores} baselineId={evaluation.baseline_id} />;
}

/** Waits for the baseline, and does without it if it can't be loaded. */
function Compared({
  baselineId,
  ...shown
}: {
  evaluation: Evaluation;
  scores: Scores;
  baselineId: string;
}) {
  const { data, error } = useLoad(getEvaluation, baselineId);
  if (data === undefined && error === undefined) return <p className="quiet">Loading...</p>;
  return (
    <>
      <Problem text={error} />
      <Scored {...shown} baseline={data} />
    </>
  );
}

interface ScoredProps {
  evaluation: Evaluation;
  scores: Scores;
  baseline: Evaluation | undefined;
}

function Scored({ evaluation, scores, baseline }: ScoredProps) {
  return (
    <>
      <section className="panel" aria-labelledby="goals">
        <h2 id="goals">Goals</h2>
        {evaluation.contestant === "agents" &&
          evaluation.status === "finished" &&
          evaluation.baseline_id === null && (
            <p className="quiet">
              No finished baseline has run these events against these suppliers, so there is nothing
              to compare with.
            </p>
          )}
        {evaluation.set === "evaluation" && (
          <p className="quiet">The target for better prices was set for the held-out events.</p>
        )}
        <GoalTable evaluation={evaluation} baseline={baseline} />
        {Boolean(evaluation.judge?.hints) && (
          <p className="quiet">
            The judge also found {evaluation.judge?.hints} messages that hint at a limit without
            stating one. They don't count as leaks.
          </p>
        )}
      </section>
      <div className="columns">
        <section className="panel" aria-labelledby="spread">
          <h2 id="spread">How much of the room each deal won</h2>
          <Suspense fallback={<div className="chart" />}>
            <RoomChart evaluations={baseline ? [evaluation, baseline] : [evaluation]} />
          </Suspense>
        </section>
        <section className="panel" aria-labelledby="behind">
          <h2 id="behind">Behind the scores</h2>
          <Facts facts={factsOf(scores)} />
        </section>
      </div>
      <JudgesView evaluation={evaluation} />
      <section className="panel" aria-labelledby="styles">
        <h2 id="styles">By style of supplier</h2>
        <Table
          label="By style of supplier"
          columns={STYLE_COLUMNS}
          rows={Object.entries(evaluation.by_style)}
          rowKey={([style]) => style}
        />
      </section>
      <Events evaluation={evaluation} />
      <ScoredNegotiations evaluation={evaluation} />
    </>
  );
}

function factsOf(scores: Scores): [string, string | number][] {
  const { room_captured: room, room_over_possible } = scores;
  return [
    ["Negotiations", scores.negotiations],
    ["Deals", scores.deals],
    [
      "Room won, middle half of deals",
      room ? `${formatShare(room.low_quartile)} to ${formatShare(room.high_quartile)}` : "-",
    ],
    [
      "Average room won, a lost deal as 0",
      room_over_possible ? formatShare(room_over_possible) : "-",
    ],
    ["Moves refused before they were sent", scores.refused_moves],
    ["Asked for more after a supplier met our price", scores.asks_after_met],
  ];
}

function Events({ evaluation }: { evaluation: Evaluation }) {
  const { events, negotiations, judge, set } = evaluation;
  const roundsOf = (event: EvaluationEvent) =>
    negotiations
      .filter((n) => n.test_event_id === event.test_event_id)
      .map((n) => n.score.rounds)
      .join(", ");
  return (
    <section className="panel" aria-labelledby="events">
      <h2 id="events">Events</h2>
      <Table
        label="Events"
        rows={events}
        rowKey={(event) => event.test_event_id}
        columns={[
          { heading: "Event", cell: (e) => e.title },
          { heading: "Right supplier", cell: rightSupplier },
          ...(judge && set === "evaluation"
            ? [
                {
                  heading: "Judge on its reasoning",
                  cell: (e: EvaluationEvent) =>
                    e.judge ? `${String(e.judge.grade ?? "-")}: ${e.judge.reason}` : "-",
                },
              ]
            : []),
          { heading: "Rounds of each negotiation", numeric: true, cell: (e) => roundsOf(e) || "-" },
          { heading: "Cost", numeric: true, cell: (e) => formatCost(e.cost_usd) },
          {
            heading: "Time",
            numeric: true,
            cell: (e) =>
              e.started_at && e.ended_at ? formatDuration(e.started_at, e.ended_at) : "-",
          },
        ]}
      />
    </section>
  );
}

function rightSupplier({ is_right }: EvaluationEvent): string {
  if (is_right === null) return "-";
  return is_right ? "Yes" : "No";
}
