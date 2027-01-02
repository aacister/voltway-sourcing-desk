import { Square } from "lucide-react";
import { Link } from "react-router";

import {
  type Evaluation,
  type EvaluationEvent,
  getEvaluation,
  listEvaluations,
  stopEvaluation,
} from "../api";
import { ActionButton } from "../components/ActionButton";
import { Loading } from "../components/Loading";
import { StartEvaluation } from "../components/StartEvaluation";
import { EvaluationState } from "../components/Status";
import { type Column, Table } from "../components/Table";
import { CONTESTANTS, isRunning, SETS } from "../evaluations";
import { formatCost, formatTime, formatUsd } from "../format";
import { useLoad } from "../useLoad";

const COLUMNS: Column<EvaluationEvent>[] = [
  { heading: "Event", cell: (e) => e.title },
  {
    heading: "Negotiations ended",
    numeric: true,
    cell: (e) =>
      e.started_at ? `${String(e.negotiations_ended)} of ${String(e.negotiations)}` : "-",
  },
  { heading: "Cost", numeric: true, cell: (e) => formatCost(e.cost_usd) },
];

/** Starts an evaluation, or follows the one that is running. */
export function Simulations() {
  const { reload, ...loaded } = useLoad(listEvaluations);
  return (
    <main>
      <h1>Simulations</h1>
      <Loading loaded={loaded}>
        {([newest]) =>
          newest ? (
            <Newest id={newest.id} reloadList={reload} />
          ) : (
            <StartEvaluation reload={reload} />
          )
        }
      </Loading>
    </main>
  );
}

/** The newest evaluation, and the way to start another once it has ended. */
function Newest({ id, reloadList }: { id: string; reloadList: () => Promise<void> }) {
  const { reload, ...loaded } = useLoad(getEvaluation, id, isRunning);
  return (
    <Loading loaded={loaded}>
      {(evaluation) => (
        <>
          {!isRunning(evaluation) && <StartEvaluation reload={reloadList} />}
          <Followed evaluation={evaluation} reload={reload} />
        </>
      )}
    </Loading>
  );
}

function Followed({ evaluation, reload }: { evaluation: Evaluation; reload: () => Promise<void> }) {
  const { contestant, set, status, events } = evaluation;
  const isOfAwards = set === "awards";
  return (
    <section className="panel" aria-labelledby="newest">
      <h2 id="newest">
        {CONTESTANTS[contestant]}, {SETS[set].toLowerCase()}
      </h2>
      <div className="byline">
        <span role="status">
          <EvaluationState status={status} />
        </span>
        <span>
          {events.filter((event) => event.ended_at).length} of {events.length}{" "}
          {isOfAwards ? "answers given" : "events ended"}
        </span>
        <span>
          {formatCost(evaluation.cost_usd)} spent, of at most{" "}
          {formatUsd(evaluation.spending_limit_usd)}
        </span>
        <span>
          Started by {evaluation.started_by}, {formatTime(evaluation.started_at)} UTC
        </span>
      </div>
      {!isOfAwards && (
        <Table
          label="Events"
          columns={[
            ...COLUMNS,
            { heading: "Stage", cell: (event) => stageOf(event, isRunning(evaluation)) },
          ]}
          rows={events}
          rowKey={(e) => e.test_event_id}
        />
      )}
      {isRunning(evaluation) ? (
        <ActionButton
          icon={Square}
          label="Stop"
          act={() => stopEvaluation(evaluation.id)}
          reload={reload}
        />
      ) : (
        <p>
          <Link to={`/scoreboard/${evaluation.id}`}>See its results</Link>
        </p>
      )}
    </section>
  );
}

function stageOf(event: EvaluationEvent, isGoingOn: boolean): string {
  if (event.ended_at) return "Ended";
  if (!event.started_at) return "Not started";
  if (!isGoingOn) return "Cut short";
  return event.negotiations_ended < event.negotiations ? "Negotiating" : "Comparing offers";
}
