import { CircleCheck, CircleX } from "lucide-react";

import type { Evaluation } from "../api";
import { GOALS } from "../goals";
import { Mark } from "./Mark";
import { Table } from "./Table";

interface Props {
  evaluation: Evaluation;
  baseline: Evaluation | undefined;
}

/** Each goal's score beside its target, and the baseline's score when there is one to compare. */
export function GoalTable({ evaluation, baseline }: Props) {
  const scored = GOALS.map((goal) => ({ ...goal, result: goal.score(evaluation) }));
  return (
    <Table
      label="Goals"
      rows={scored}
      rowKey={(goal) => goal.short}
      columns={[
        { heading: "Goal", cell: (goal) => goal.name },
        { heading: "Score", numeric: true, cell: (goal) => goal.result ?? "-" },
        { heading: "Target", numeric: true, cell: (goal) => goal.target },
        ...(evaluation.status === "finished"
          ? [
              {
                heading: "Result",
                cell: (goal: (typeof scored)[number]) =>
                  goal.result ? <Result isMet={goal.isMet(evaluation)} /> : "-",
              },
            ]
          : []),
        ...(baseline
          ? [
              {
                heading: "Baseline",
                numeric: true,
                cell: (goal: (typeof scored)[number]) => goal.score(baseline) ?? "-",
              },
            ]
          : []),
      ]}
    />
  );
}

function Result({ isMet }: { isMet: boolean }) {
  return isMet ? (
    <Mark icon={CircleCheck} color="green">
      Met
    </Mark>
  ) : (
    <Mark icon={CircleX} color="raspberry">
      Missed
    </Mark>
  );
}
