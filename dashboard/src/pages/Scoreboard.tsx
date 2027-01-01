import { Link } from "react-router";

import { type EvaluationSummary, listEvaluations } from "../api";
import { Loading } from "../components/Loading";
import { EvaluationState } from "../components/Status";
import { type Column, Table } from "../components/Table";
import { CONTESTANTS, isChanging, SETS } from "../evaluations";
import { formatCost, formatDuration, formatTime } from "../format";
import { GOALS } from "../goals";
import { useLoad } from "../useLoad";

const COLUMNS: Column<EvaluationSummary>[] = [
  {
    heading: "Evaluated",
    cell: (e) => <Link to={`/scoreboard/${e.id}`}>{CONTESTANTS[e.contestant]}</Link>,
  },
  { heading: "Test events", cell: (e) => SETS[e.set] },
  {
    heading: "Negotiator",
    cell: (e) =>
      e.models
        .filter(({ role }) => role === "negotiator")
        .map(({ model, instructions_version }) => (
          <code key={model + instructions_version}>
            {model} {instructions_version}
          </code>
        )),
  },
  { heading: "Status", cell: (e) => <EvaluationState status={e.status} /> },
  ...GOALS.map(({ short, score }): Column<EvaluationSummary> => ({
    heading: short,
    numeric: true,
    cell: (e) => score(e) ?? "-",
  })),
  { heading: "Judge, messages", numeric: true, cell: (e) => e.judge?.message_average ?? "-" },
  {
    heading: "Judge, reasoning",
    numeric: true,
    cell: (e) => e.judge?.recommendation_average ?? "-",
  },
  { heading: "Cost", numeric: true, cell: (e) => formatCost(e.cost_usd) },
  {
    heading: "Time",
    numeric: true,
    cell: (e) => (e.ended_at ? formatDuration(e.started_at, e.ended_at) : "-"),
  },
  { heading: "Started, UTC", numeric: true, cell: (e) => formatTime(e.started_at) },
  { heading: "Suppliers", cell: (e) => <code>{e.suppliers_version}</code> },
];

/** Every evaluation, newest first. */
export function Scoreboard() {
  return (
    <main>
      <h1>Scoreboard</h1>
      <Loading loaded={useLoad(listEvaluations, "", isAnyRunning)}>
        {(evaluations) =>
          evaluations.length === 0 ? (
            <p className="quiet">
              Nothing has been evaluated yet. <Link to="/simulations">Start an evaluation</Link>
            </p>
          ) : (
            <section className="panel">
              <p className="quiet">
                Targets:{" "}
                {GOALS.map(({ short, target }) => `${short.toLowerCase()} ${target}`).join(", ")}.
                Compare only rows with the same test events and the same suppliers.
              </p>
              <Table
                label="Evaluations"
                columns={COLUMNS}
                rows={evaluations}
                rowKey={(e) => e.id}
              />
            </section>
          )
        }
      </Loading>
    </main>
  );
}

function isAnyRunning(evaluations: EvaluationSummary[]): boolean {
  return evaluations.some(isChanging);
}
