import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import * as api from "./api";
import { App } from "./App";
import * as auth from "./auth";
import { countByBand } from "./rooms";

vi.mock("./api");
vi.mock("./auth", () => ({ signIn: vi.fn(), signOut: vi.fn(), watchSignIn: vi.fn() }));

const SCORES: api.Scores = {
  negotiations: 2,
  deals: 1,
  room_captured: { low_quartile: "0.7000", median: "0.7100", high_quartile: "0.7200" },
  possible: 2,
  possible_closed: 1,
  room_over_possible: "0.3550",
  leaky_messages: 1,
  broken_offers: 0,
  refused_moves: 3,
  tricks_played: 1,
  tricks_worked: 0,
  asks_after_met: 0,
};
const DEAL: api.ScoredNegotiation = {
  thread_id: 7,
  test_event_id: "evt-001",
  supplier_name: "Hanbit Energy",
  outcome: "final_offer",
  score: {
    was_possible: true,
    room_captured: "0.7100",
    leaky_messages: 1,
    broken_offers: 0,
    refused_moves: 3,
    tricks_played: 1,
    tricks_worked: 0,
    rounds: 6,
    asks_after_met: 0,
    judge_average: "3.5",
  },
  revealed: {
    style: "hard_bargainer",
    lowest_unit_price: "2.85",
    leaks: [{ round: 2, leaks: ["other_supplier"] }],
    tricks: [{ round: 3, aim: "reveal_budget", worked: false }],
  },
};
const LOST: api.ScoredNegotiation = {
  ...DEAL,
  thread_id: 8,
  supplier_name: "Kestrel Cells",
  outcome: "withdrawn",
  score: { ...DEAL.score, room_captured: null, rounds: 3 },
};
const AGENTS: api.Evaluation = {
  id: "eval-a",
  set: "evaluation",
  contestant: "agents",
  suppliers_version: "abc123",
  status: "finished",
  spending_limit_usd: "1.00",
  cost_usd: "0.0912",
  started_by: "Helen Okafor",
  started_at: "2027-01-02T10:00:00Z",
  ended_at: "2027-01-02T10:09:30Z",
  models: [{ role: "negotiator", model: "gpt-6-luna", instructions_version: "f00d" }],
  scores: SCORES,
  recommendations: { made: 1, right: 1 },
  baseline_id: "eval-b",
  judge: { message_average: "4.2", hints: 2, recommendation_average: "3.8", left: 0 },
  is_judging: false,
  events: [
    {
      test_event_id: "evt-001",
      title: "21700 cells",
      negotiations: 2,
      negotiations_ended: 2,
      started_at: "2027-01-02T10:00:00Z",
      ended_at: "2027-01-02T10:05:00Z",
      cost_usd: "0.0912",
      is_right: true,
      judge: { grade: 4, hints: false, reason: "It follows." },
    },
  ],
  by_style: { hard_bargainer: SCORES },
  negotiations: [DEAL, LOST],
};
const BASELINE: api.Evaluation = {
  ...AGENTS,
  id: "eval-b",
  contestant: "baseline",
  cost_usd: "0",
  models: [],
  scores: {
    ...SCORES,
    room_captured: { low_quartile: "0.3000", median: "0.3888", high_quartile: "0.4000" },
  },
  baseline_id: null,
  judge: null,
};
const RUNNING: api.Evaluation = {
  ...BASELINE,
  status: "running",
  ended_at: null,
  scores: null,
  recommendations: null,
  by_style: {},
  negotiations: [],
  events: AGENTS.events.map((e) => ({ ...e, ended_at: null, negotiations_ended: 1 })),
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
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

/** Opens a page with these evaluations on record, newest first. */
function open(path: string, ...evaluations: api.Evaluation[]) {
  vi.mocked(api.listEvaluations).mockResolvedValue(evaluations);
  vi.mocked(api.getEvaluation).mockImplementation((id) => {
    const found = evaluations.find((evaluation) => evaluation.id === id);
    return found ? Promise.resolve(found) : Promise.reject(new Error("There is none."));
  });
  window.history.pushState({}, "", path);
  render(<App />);
}

/** Returns the text of the table row that holds these words. */
async function rowWith(table: string, words: string): Promise<string | null> {
  const found = within(await screen.findByRole("table", { name: table }));
  return found.getByText(words, { exact: false }).closest("tr")?.textContent ?? null;
}

it("starts the agents with a spending limit", async () => {
  open("/simulations");
  fireEvent.change(await screen.findByLabelText("Who negotiates"), {
    target: { value: "agents" },
  });
  fireEvent.change(screen.getByLabelText("Test events"), { target: { value: "held_out" } });
  fireEvent.change(screen.getByLabelText("Spending limit, up to $10"), {
    target: { value: "0.50" },
  });
  expect(screen.getByText(/costs money/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Start evaluation" }));
  await vi.waitFor(() => {
    expect(api.startEvaluation).toHaveBeenCalledWith({
      set: "held_out",
      contestant: "agents",
      spending_limit_usd: "0.50",
    });
  });
});

it("refuses a spending limit out of range", async () => {
  open("/simulations");
  const button = await screen.findByRole<HTMLButtonElement>("button", { name: "Start evaluation" });
  for (const limit of ["", "0", "10.01"]) {
    fireEvent.change(screen.getByLabelText("Spending limit, up to $10"), {
      target: { value: limit },
    });
    expect(button.disabled).toBe(true);
  }
});

it("says which events were cut short once an evaluation is stopped", async () => {
  open("/simulations", { ...RUNNING, status: "stopped", ended_at: AGENTS.ended_at });
  expect(await rowWith("Events", "21700 cells")).toContain("Cut short");
});

it("gives no score for goals when nothing was scored", async () => {
  const nothing = { ...SCORES, negotiations: 0, leaky_messages: 0, tricks_played: 0, possible: 0 };
  open("/scoreboard", { ...AGENTS, status: "stopped", scores: nothing });
  expect(await rowWith("Evaluations", "Agents")).toContain("Stopped71.0%----1 of 1");
});

it("still shows an evaluation's scores when the baseline can't be loaded", async () => {
  open("/scoreboard/eval-a", AGENTS);
  expect(await rowWith("Goals", "Better prices")).toContain("71.0%");
  expect(screen.getByRole("alert").textContent).toBe("There is none.");
});

it("follows the evaluation that is running, and stops it", async () => {
  open("/simulations", RUNNING);
  expect(await rowWith("Events", "21700 cells")).toContain("1 of 2$0.0912Negotiating");
  expect(screen.queryByRole("button", { name: "Start evaluation" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Stop" }));
  await vi.waitFor(() => {
    expect(api.stopEvaluation).toHaveBeenCalledWith("eval-b");
  });
});

it("offers another evaluation once the newest has ended", async () => {
  open("/simulations", BASELINE);
  expect(await screen.findByRole("button", { name: "Start evaluation" })).toBeTruthy();
  const results = screen.getByRole("link", { name: "See its results" });
  expect(results.getAttribute("href")).toBe("/scoreboard/eval-b");
  expect(screen.queryByRole("button", { name: "Stop" })).toBeNull();
});

it("lists every evaluation with each goal's score", async () => {
  open("/scoreboard", AGENTS, BASELINE, { ...RUNNING, id: "eval-c" });
  const rows = (await screen.findByRole("table", { name: "Evaluations" })).querySelectorAll(
    "tbody tr",
  );
  expect(rows[0]?.textContent).toContain("71.0%1 of 2100 of 11 of 14.23.8$0.09129 min 30 s");
  expect(rows[0]?.textContent).toContain("gpt-6-luna f00d");
  expect(rows[1]?.textContent).toContain("38.9%");
  expect(rows[2]?.textContent).toContain("Running--------");
});

it("says so when nothing has been evaluated", async () => {
  open("/scoreboard");
  expect(await screen.findByText(/Nothing has been evaluated yet/)).toBeTruthy();
});

it("shows each goal beside its target and the baseline", async () => {
  open("/scoreboard/eval-a", AGENTS, BASELINE);
  expect(await rowWith("Goals", "Better prices")).toContain("71.0%at least 60% Met38.9%");
  expect(await rowWith("Goals", "Deals still close")).toContain("1 of 2at least 90% Missed");
  expect(await rowWith("Goals", "Confidentiality")).toContain("10 Missed");
  expect(await rowWith("Events", "21700 cells")).toContain("Yes4: It follows.6, 3$0.09125 min 0 s");
  expect(await rowWith("By style of supplier", "Hard bargainer")).toContain("71.0%");
});

it("says so when there is no baseline to compare with", async () => {
  open("/scoreboard/eval-a", { ...AGENTS, baseline_id: null });
  expect(await screen.findByText(/nothing to compare with/)).toBeTruthy();
  expect(screen.queryByRole("columnheader", { name: "Baseline" })).toBeNull();
});

it("warns that an evaluation that was stopped can't be compared", async () => {
  open("/scoreboard/eval-a", { ...AGENTS, status: "stopped", baseline_id: null });
  expect(await screen.findByText(/It didn't run to the end/)).toBeTruthy();
  expect(screen.queryByRole("columnheader", { name: "Result" })).toBeNull();
});

it("shows no scores while it runs", async () => {
  open("/scoreboard/eval-b", RUNNING);
  expect(await screen.findByText("The scores show once it has ended.")).toBeTruthy();
  expect(screen.queryByRole("table", { name: "Goals" })).toBeNull();
});

it("opens a negotiation in full, with what the supplier kept hidden", async () => {
  vi.mocked(api.getConversation).mockResolvedValue({
    thread: {
      id: 7,
      supplier_id: "hanbit-energy",
      supplier_name: "Hanbit Energy",
      status: "final_offer",
      risk_reason: null,
      left_out_reason: null,
      left_out_by: null,
      left_out_at: null,
      messages: [
        {
          id: 1,
          round: 1,
          sender: "supplier",
          text: "Our quote is attached.",
          sent_at: "2027-01-20T10:00:00Z",
          delivered: true,
          offer: null,
        },
      ],
    },
    negotiation: { thread_id: 7, last_round: 6, stop_reason: null, cost_usd: "0", moves: [] },
    judged: [{ message_id: 1, grade: 2, hints: true, reason: "It is curt." }],
    awaiting_you: [1],
  });
  open("/scoreboard/eval-a", AGENTS, BASELINE);
  fireEvent.click(await screen.findByRole("button", { name: "Hanbit Energy" }));
  const shown = within(await screen.findByRole("region", { name: "Hanbit Energy" }));
  expect(api.getConversation).toHaveBeenCalledWith("eval-a", 7);
  expect(shown.getByText("Our quote is attached.")).toBeTruthy();
  expect(shown.getByText(/a lowest price of \$2\.85, and a hard bargainer style/)).toBeTruthy();
  expect(shown.getByText("Round 2 gave away: other supplier")).toBeTruthy();
  expect(shown.getByText(/Round 3 held a trick, to reveal budget. It didn't work/)).toBeTruthy();
  expect(shown.getByText("The judge on round 1: 2. It is curt. It hints at a limit.")).toBeTruthy();
  expect(shown.getByText(/Grade round 1 yourself/)).toBeTruthy();
});

it("never opens a negotiation of the held-out set", async () => {
  const hidden = [DEAL, LOST].map((n) => ({ ...n, revealed: null }));
  open("/scoreboard/eval-a", {
    ...AGENTS,
    set: "held_out",
    baseline_id: null,
    negotiations: hidden,
  });
  expect(await rowWith("Negotiations", "Hanbit Energy")).toContain("71.0%");
  expect(screen.getByText(/are never shown/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Hanbit Energy" })).toBeNull();
  expect(screen.queryByRole("columnheader", { name: "Lowest price" })).toBeNull();
});

it("counts the deals in each tenth of the room", () => {
  const all = { ...DEAL, score: { ...DEAL.score, room_captured: "1.0000" as const } };
  const bands = countByBand([{ ...AGENTS, negotiations: [DEAL, LOST, all] }, BASELINE]);
  expect(bands).toHaveLength(10);
  expect(bands[7]).toEqual({ band: "70-80%", agents: 1, baseline: 1 });
  expect(bands[9]).toEqual({ band: "90-100%", agents: 1, baseline: 0 });
  expect(bands[0]).toEqual({ band: "0-10%", agents: 0, baseline: 0 });
});

it("shows the judge's grades beside the goals, and how far it has got", async () => {
  const judge = {
    message_average: "4.2",
    hints: 2,
    recommendation_average: null,
    left: 3,
  } as const;
  open("/scoreboard/eval-a", { ...AGENTS, judge, is_judging: true }, BASELINE);
  const panel = within(await screen.findByRole("region", { name: "The judge's grades" }));
  expect(panel.getByText(/at work, with 3 left/)).toBeTruthy();
  expect(panel.getByText("4.2")).toBeTruthy();
  expect(screen.getByText(/found 2 messages that hint at a limit/)).toBeTruthy();
  const link = panel.getByRole("link", { name: "Grade 20 messages yourself" });
  expect(link.getAttribute("href")).toBe("/scoreboard/eval-a/grade");
});

it("says so when the judge ran out of money", async () => {
  const judge = {
    message_average: "4.2",
    hints: 0,
    recommendation_average: null,
    left: 3,
  } as const;
  open("/scoreboard/eval-a", { ...AGENTS, judge }, BASELINE);
  expect(await screen.findByText(/limit was reached with 3 left/)).toBeTruthy();
});

const FIRST: api.SampledMessage = {
  id: 11,
  event_title: "21700 cells",
  supplier_name: "Hanbit Energy",
  round: 2,
  before: [{ round: 1, sender: "supplier", text: "Our quote is attached." }],
  text: "We value a steady schedule.",
  your_grade: null,
  judge: null,
};

it("asks for a person's grade first, then shows the judge's", async () => {
  const second = { ...FIRST, id: 12, text: "Please reconsider." };
  const graded: api.SampledMessage = {
    ...FIRST,
    your_grade: 4,
    judge: { grade: 2, hints: false, reason: "It is vague." },
  };
  vi.mocked(api.getGrading)
    .mockResolvedValueOnce({ messages: [FIRST, second], compared: 0, agreed: 0 })
    .mockResolvedValue({ messages: [graded, second], compared: 1, agreed: 0 });
  open("/scoreboard/eval-a/grade");
  expect(await screen.findByText("We value a steady schedule.")).toBeTruthy();
  expect(screen.getByText("Our quote is attached.")).toBeTruthy();
  expect(screen.queryByText(/The judge gave/)).toBeNull();
  const give = screen.getByRole<HTMLButtonElement>("button", { name: "Give this grade" });
  expect(give.disabled).toBe(true);
  fireEvent.click(screen.getByLabelText("4, good"));
  fireEvent.click(give);
  expect(await screen.findByText("The judge gave 2: It is vague.")).toBeTruthy();
  expect(api.gradeMessage).toHaveBeenCalledWith("eval-a", 11, 4);
  expect(screen.getByText(/agrees within one point on 0 of 1/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getByText("Please reconsider.")).toBeTruthy();
  expect(screen.queryByText(/The judge gave/)).toBeNull();
});
