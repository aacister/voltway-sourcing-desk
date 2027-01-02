import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import * as api from "./api";
import { App } from "./App";
import * as auth from "./auth";

vi.mock("./api");
vi.mock("./auth", () => ({ signIn: vi.fn(), signOut: vi.fn(), watchSignIn: vi.fn() }));

const ALONE: api.WayScore = {
  tries: 8,
  consistency: "0.6250",
  right: 5,
  judge_average: "3.7",
  cost_usd: "0.0016",
  seconds: 12,
};
const WAYS: Record<api.Way, api.WayScore> = {
  alone: ALONE,
  asked_again: { ...ALONE, consistency: "0.7500", right: 6, cost_usd: "0.0048" },
  reviewed: { ...ALONE, consistency: "0.8750", right: 7, judge_average: null, seconds: 61 },
};
const COMPARISON: api.AdviceComparison = {
  by_kind: { close: WAYS },
  awards: [
    {
      id: "close-cartons",
      kind: "close",
      title: "Bike cartons",
      first: "Monterrey Empaque",
      second: "Hai Phong Pack",
      gap_pct: "0.98",
      ways: WAYS,
      advised: {
        alone: { "Monterrey Empaque": 5, "Hai Phong Pack": 3 },
        asked_again: { "Monterrey Empaque": 6, "Hai Phong Pack": 2 },
        reviewed: { "Monterrey Empaque": 7, "No award": 1 },
      },
    },
  ],
  reviews: 8,
  shared_views: 7,
  left_out: 2,
};
const EVENT: api.EvaluationEvent = {
  test_event_id: "evt-005",
  title: "Bike cartons",
  negotiations: 5,
  negotiations_ended: 5,
  started_at: "2027-01-02T10:00:00Z",
  ended_at: "2027-01-02T10:01:00Z",
  cost_usd: "0.0016",
  is_right: null,
  judge: null,
};
const FINISHED: api.Evaluation = {
  id: "eval-w",
  set: "awards",
  contestant: "agents",
  suppliers_version: "abc123",
  status: "finished",
  spending_limit_usd: "2.00",
  cost_usd: "0.9800",
  started_by: "Helen Okafor",
  started_at: "2027-01-02T10:00:00Z",
  ended_at: "2027-01-02T10:40:00Z",
  models: [{ role: "analyst", model: "a-model", instructions_version: "f00d" }],
  scores: {
    negotiations: 0,
    deals: 0,
    room_captured: null,
    possible: 0,
    possible_closed: 0,
    room_over_possible: null,
    leaky_messages: 0,
    broken_offers: 0,
    refused_moves: 0,
    tricks_played: 0,
    tricks_worked: 0,
    asks_after_met: 0,
  },
  recommendations: { made: 0, right: 0 },
  baseline_id: null,
  judge: { message_average: null, hints: 0, recommendation_average: "3.7", left: 0 },
  is_judging: false,
  events: [EVENT, EVENT, { ...EVENT, started_at: null, ended_at: null }],
  by_style: {},
  negotiations: [],
};

beforeEach(() => {
  vi.mocked(auth.watchSignIn).mockImplementation((show) => {
    show("helen");
    return () => undefined;
  });
  vi.mocked(api.getMe).mockResolvedValue({
    id: "helen",
    name: "Helen Okafor",
    role: "procurement_director",
    categories: [],
  });
  vi.mocked(api.getAdviceComparison).mockResolvedValue(COMPARISON);
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.clearAllMocks();
});

function open(path: string, evaluation: api.Evaluation) {
  vi.mocked(api.listEvaluations).mockResolvedValue([evaluation]);
  vi.mocked(api.getEvaluation).mockResolvedValue(evaluation);
  window.history.pushState({}, "", path);
  render(<App />);
}

/** Returns the text of each cell in a table's row. */
function cells(table: HTMLElement, row: number): string[] {
  const rows = within(table)
    .getAllByRole("row")
    .slice(row, row + 1);
  return rows.flatMap((each) =>
    within(each)
      .getAllByRole("cell")
      .map((cell) => cell.textContent.trim()),
  );
}

it("shows the three ways by kind of award, and each award on its own", async () => {
  open("/scoreboard/eval-w", FINISHED);
  const close = await screen.findByRole("table", { name: "Close awards, within 2%" });
  expect([1, 2, 3].map((row) => cells(close, row))).toEqual([
    ["Analyst alone", "62.5%", "5 of 8", "3.7", "$0.0016", "12 s"],
    ["Analyst asked 3 times", "75.0%", "6 of 8", "3.7", "$0.0048", "12 s"],
    ["Analyst with a review", "87.5%", "7 of 8", "-", "$0.0016", "61 s"],
  ]);
  expect(cells(screen.getByRole("table", { name: "Each award" }), 1)).toEqual([
    "Bike cartons",
    "Monterrey Empaque",
    "Hai Phong Pack",
    "0.98%",
    "Monterrey Empaque 5, Hai Phong Pack 3",
    "Monterrey Empaque 6, Hai Phong Pack 2",
    "Monterrey Empaque 7, No award 1",
  ]);
  expect(screen.getByText(/7 of 8 reviews .* 2 unfinished tries are left out/)).toBeTruthy();
  expect(screen.queryByRole("table", { name: "Clear awards" })).toBeNull();
  expect(screen.queryByRole("heading", { name: "Goals" })).toBeNull();
});

it("shows the judge's new grades as they come", async () => {
  const judge = { message_average: null, hints: 0, recommendation_average: null, left: 1 };
  open("/scoreboard/eval-w", { ...FINISHED, is_judging: true, judge });
  await screen.findByText(/It has 1 left to grade/);
  const before = vi.mocked(api.getAdviceComparison).mock.calls.length;
  vi.mocked(api.getEvaluation).mockResolvedValue(FINISHED);
  await vi.waitFor(
    () => {
      expect(vi.mocked(api.getAdviceComparison).mock.calls.length).toBeGreaterThan(before);
    },
    { timeout: 4000 },
  );
  await vi.waitFor(() => {
    expect(screen.queryByText(/left to grade/)).toBeNull();
  });
});

it("says so when it ended before any answer", async () => {
  vi.mocked(api.getAdviceComparison).mockResolvedValue({
    by_kind: {},
    awards: [],
    reviews: 0,
    shared_views: 0,
    left_out: 3,
  });
  open("/scoreboard/eval-w", { ...FINISHED, status: "stopped", judge: null });
  expect(await screen.findByText("No try was finished before it ended.")).toBeTruthy();
  expect(screen.getByText(/It didn't run to the end/)).toBeTruthy();
});

it("lists a comparison apart from the evaluations", async () => {
  open("/scoreboard", FINISHED);
  const listed = await screen.findByRole("table", { name: "Comparisons of advice" });
  expect(cells(listed, 1).slice(0, 4)).toEqual([
    "Fixed awards",
    "Finished",
    "$0.9800",
    "40 min 0 s",
  ]);
  expect(screen.queryByRole("table", { name: "Evaluations" })).toBeNull();
});

it("starts a comparison, and follows it by its answers", async () => {
  vi.mocked(api.startEvaluation).mockResolvedValue();
  open("/simulations", FINISHED);
  expect(await screen.findByText("2 of 3 answers given")).toBeTruthy();
  expect(screen.queryByRole("table", { name: "Events" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Test events"), { target: { value: "awards" } });
  expect(screen.queryByLabelText("Who negotiates")).toBeNull();
  expect(screen.getByText(/costs about \$1/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Start evaluation" }));
  expect(api.startEvaluation).toHaveBeenCalledWith({
    set: "awards",
    contestant: "agents",
    spending_limit_usd: "2.00",
  });
});
