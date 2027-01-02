/** Words for evaluations, shared by the pages that show them. */
import type { Contestant, EvaluationSummary, TestSet, Way } from "./api";

export const SETS: Record<TestSet, string> = {
  evaluation: "Evaluation set",
  held_out: "Held-out set",
  awards: "Fixed awards",
};
export const WAYS: Record<Way, string> = {
  alone: "Analyst alone",
  asked_again: "Analyst asked 3 times",
  reviewed: "Analyst with a review",
};
export const CONTESTANTS: Record<Contestant, string> = {
  agents: "Agents",
  baseline: "Baseline",
};

/** Says whether its numbers may still change. */
export function isChanging(evaluation: Pick<EvaluationSummary, "status" | "is_judging">): boolean {
  return isRunning(evaluation) || evaluation.is_judging;
}

export function isRunning({ status }: Pick<EvaluationSummary, "status">): boolean {
  return status === "running";
}
