import { Link } from "react-router";

import { type EvaluationSummary, listEvaluations } from "../api";
import { Loading } from "../components/Loading";
import { EvaluationState } from "../components/Status";
import { type Column, Table } from "../components/Table";
import { CONTESTANTS, isChanging, SETS } from "../evaluations";
import { formatCost, formatDuration, formatTime } from "../format";
import { GOALS } from "../goals";
import { useLoad } from "../useLoad";

const COST_AND_TIME: Column<EvaluationSummary>[] = [
  { heading: "Cost", numeric: true, cell: (e) => formatCost(e.cost_usd) },
  {
    heading: "Time",
    numeric: true,
    cell: (e) => (e.ended_at ? formatDuration(e.started_at, e.ended_at) : "-"),
  },
  { heading: "Started, UTC", numeric: true, cell: (e) => formatTime(e.started_at) },
];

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
  ...COST_AND_TIME,
  { heading: "Suppliers", cell: (e) => <code>{e.suppliers_version}</code> },
];

const ADVICE_COLUMNS: Column<EvaluationSummary>[] = [
  { heading: "Compared", cell: (e) => <Link to={`/scoreboard/${e.id}`}>{SETS[e.set]}</Link> },
  { heading: "Status", cell: (e) => <EvaluationState status={e.status} /> },
  ...COST_AND_TIME,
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
            <>
              <Negotiated evaluations={evaluations.filter(({ set }) => set !== "awards")} />
              <Advised evaluations={evaluations.filter(({ set }) => set === "awards")} />
            </>
          )
        }
      </Loading>
    </main>
  );
}

function Negotiated({ evaluations }: { evaluations: EvaluationSummary[] }) {
  if (evaluations.length === 0) return null;
  return (
    <section className="panel">
      <p className="quiet">
        Targets: {GOALS.map(({ short, target }) => `${short.toLowerCase()} ${target}`).join(", ")}.
        Compare only rows with the same test events and the same suppliers.
      </p>
      <Table label="Evaluations" columns={COLUMNS} rows={evaluations} rowKey={(e) => e.id} />
    </section>
  );
}

function Advised({ evaluations }: { evaluations: EvaluationSummary[] }) {
  if (evaluations.length === 0) return null;
  return (
    <section className="panel" aria-labelledby="advice">
      <h2 id="advice">Is an award review worth it?</h2>
      <Table
        label="Comparisons of advice"
        columns={ADVICE_COLUMNS}
        rows={evaluations}
        rowKey={(e) => e.id}
      />
    </section>
  );
}

function isAnyRunning(evaluations: EvaluationSummary[]): boolean {
  return evaluations.some(isChanging);
}
