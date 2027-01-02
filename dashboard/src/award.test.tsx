import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import * as api from "./api";
import { App } from "./App";
import * as auth from "./auth";

vi.mock("./api");
vi.mock("./auth", () => ({ signIn: vi.fn(), signOut: vi.fn(), watchSignIn: vi.fn() }));

const MAYA = {
  id: "maya",
  name: "Maya Lindqvist",
  role: "category_manager",
  categories: ["battery_cells"],
};
const HELEN = { ...MAYA, name: "Helen Okafor", role: "procurement_director", categories: [] };
const FIRST: api.ComparedOffer = {
  rank: 1,
  supplier_id: "mizuho",
  supplier_name: "Mizuho",
  country: "JP",
  offer: {
    unit_price: "2.95",
    currency: "USD",
    quantity: 300000,
    incoterm: "CIF",
    lead_time_days: 50,
    payment_terms_days: 45,
  },
  price: "885000.00",
  freight: "0.00",
  duty: "30090.00",
  quality_risk: "1416.00",
  payment_credit: "8728.77",
  total: "907777.23",
  per_unit: "3.0259",
  chargeable_weight_kg: "0.075",
  freight_usd_per_kg: "0.420",
  freight_effective_from: "2026-10-01",
  duty_rate_pct: "3.40",
  duty_effective_from: "2024-01-01",
  defect_rate_pct: "0.08",
  more_than_first: "0.00",
  more_than_first_pct: "0.00",
  needs_director: true,
};
const SECOND: api.ComparedOffer = {
  ...FIRST,
  rank: 2,
  supplier_id: "kestrel",
  supplier_name: "Kestrel",
  price: "45000.00",
  total: "1016309.67",
  more_than_first: "108532.44",
  more_than_first_pct: "11.96",
  needs_director: false,
};
const WAITING: api.SourcingEvent = {
  id: "evt-1",
  title: "21700 cells",
  category: "battery_cells",
  status: "waiting_for_award",
  manager_name: "Maya Lindqvist",
  request: "21700 cells, please.",
  opens_on: "2027-01-11",
  clock: { time: "2027-01-28T09:00:00Z", speed: 40320 },
  stop_reason: null,
  questions: [],
  budget_usd: null,
  target_cost_per_unit_usd: null,
  walk_away_cost_per_unit_usd: null,
  floor_unit_price_usd: null,
  rfq: null,
  shortlist: [],
  threads: [],
  negotiations: [],
  offers: [FIRST, SECOND],
  is_near_tie: false,
  is_sole_source: false,
  recommendation: {
    supplier_id: "mizuho",
    supplier_name: "Mizuho",
    explanation: "It costs the least.",
    citations: [{ id: "POL-6.2", title: "Recommendation" }],
  },
  review: null,
  award: null,
  ending: null,
  costs: [{ role: "analyst", cost_usd: "0.0012" }],
};

/** Opens the event as someone. */
function open(user: api.User, event: api.SourcingEvent = WAITING) {
  vi.mocked(api.getMe).mockResolvedValue(user);
  vi.mocked(api.getEvent).mockResolvedValue(event);
  window.history.pushState({}, "", "/events/evt-1");
  render(<App />);
}

const awardButton = () => screen.findByRole<HTMLButtonElement>("button", { name: "Approve award" });
const cells = (row: HTMLElement) =>
  [...row.querySelectorAll("td")].map((cell) => cell.textContent.trim());

beforeEach(() => {
  vi.mocked(auth.watchSignIn).mockImplementation((report) => {
    report("someone");
    return vi.fn();
  });
});
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

it("shows each part of the total cost and every rate with its date", async () => {
  open(MAYA);
  const totals = await screen.findByRole("table", { name: "Total cost" });
  const [, first, second] = within(totals).getAllByRole("row").map(cells);
  expect(first).toEqual([
    "1",
    "Mizuho",
    "$885,000.00",
    "$0.00",
    "$30,090.00",
    "$1,416.00",
    "-$8,728.77",
    "$907,777.23",
    "$3.0259",
    "-",
  ]);
  expect(second?.at(-1)).toBe("$108,532.44, 11.96%");
  const rates = screen.getByRole("table", { name: "Rates" });
  expect(cells(within(rates).getAllByRole("row")[1] as HTMLElement)).toEqual([
    "Mizuho",
    "$2.95 x 300,000",
    "Japan, CIF",
    "0.075 kg",
    "$0.42, Oct 1, 2026",
    "3.40%, Jan 1, 2024",
    "0.08%",
    "45 days",
  ]);
  expect(screen.queryByText(/within 1%/)).toBeNull();
  expect(screen.getByText("$0.0012")).toBeTruthy();
});

it("leaves an award over the limit to the director", async () => {
  open(MAYA);
  expect(await screen.findByText(/the procurement director must approve it/)).toBeTruthy();
  const choice = await screen.findByLabelText("Supplier");
  expect(screen.queryByRole("button", { name: "Approve award" })).toBeNull();
  fireEvent.change(choice, { target: { value: "kestrel" } });
  expect(await awardButton()).toBeTruthy();
  cleanup();
  open(HELEN);
  await screen.findByText(/Helen Okafor, /);
  const button = await awardButton();
  expect(button.disabled).toBe(false);
  fireEvent.click(button);
  await vi.waitFor(() => {
    expect(api.approveAward).toHaveBeenCalledExactlyOnceWith("evt-1", {
      supplier_id: "mizuho",
      reason: null,
      sole_source_reason: null,
    });
  });
});

it("asks why, when the award isn't the one recommended", async () => {
  open(MAYA, { ...WAITING, is_sole_source: true });
  fireEvent.change(await screen.findByLabelText("Supplier"), { target: { value: "kestrel" } });
  const button = await awardButton();
  expect(button.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/not following the recommendation/), {
    target: { value: "A second source." },
  });
  expect(button.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/only one supplier/), { target: { value: "Certified." } });
  fireEvent.click(button);
  await vi.waitFor(() => {
    expect(api.approveAward).toHaveBeenCalledExactlyOnceWith("evt-1", {
      supplier_id: "kestrel",
      reason: "A second source.",
      sole_source_reason: "Certified.",
    });
  });
});

it("shows a near-tie, and what a recommendation that isn't first costs", async () => {
  const recommendation = {
    supplier_id: "kestrel",
    supplier_name: "Kestrel",
    explanation: "Safer.",
    citations: [],
  };
  open(MAYA, { ...WAITING, recommendation, is_near_tie: true });
  const panel = await screen.findByRole("region", { name: "Recommendation" });
  expect(panel.textContent).toContain("It costs $108,532.44 more (11.96%)");
  expect(screen.getByText(/within 1% on total cost/)).toBeTruthy();
});

it("doesn't call an equal total cost dearer", async () => {
  const recommendation = {
    supplier_id: "kestrel",
    supplier_name: "Kestrel",
    explanation: "Equal.",
    citations: [],
  };
  const second = { ...SECOND, more_than_first: "0.00", more_than_first_pct: "0.00" } as const;
  open(MAYA, { ...WAITING, offers: [FIRST, second], recommendation });
  await screen.findByText("Equal.");
  expect(screen.queryByText(/isn't the lowest total cost/)).toBeNull();
});

it("has nothing to award when nobody came within reach", async () => {
  const recommendation = {
    supplier_id: null,
    supplier_name: null,
    explanation: "Too dear.",
    citations: [],
  };
  open(HELEN, { ...WAITING, offers: [], recommendation });
  expect(await screen.findByText("No award")).toBeTruthy();
  expect(screen.getByText(/There is no final offer to award/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Approve award" })).toBeNull();
});

it("shows who approved the award, and leaves nothing to press", async () => {
  const award = {
    supplier_id: "kestrel",
    supplier_name: "Kestrel",
    reason: "A second source.",
    sole_source_reason: null,
    approved_by: "Helen Okafor",
    approved_at: "2027-01-28T10:00:00Z",
  };
  open(HELEN, { ...WAITING, status: "done", award });
  const outcome = await screen.findByRole("region", { name: "Awarded to Kestrel" });
  expect(outcome.textContent).toContain("Helen Okafor");
  expect(outcome.textContent).toContain("A second source.");
  await screen.findByText(/Helen Okafor, procurement director/);
  expect(screen.queryByText(/Waits for suppliers/)).toBeNull();
  expect(screen.queryByRole("button", { name: "Approve award" })).toBeNull();
  expect(screen.queryByRole("button", { name: "End event" })).toBeNull();
});

it("ends an event with a reason, unless it isn't theirs to end", async () => {
  open({ ...MAYA, categories: ["tires"] });
  await screen.findByText(/Maya Lindqvist, category manager/);
  await screen.findByRole("region", { name: "Award" });
  expect(screen.queryByRole("button", { name: "End event" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Approve award" })).toBeNull();
  cleanup();
  open(MAYA);
  const end = await screen.findByRole<HTMLButtonElement>("button", { name: "End event" });
  expect(end.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Reason for ending this event"), {
    target: { value: "Plans changed." },
  });
  const ending = { reason: "Plans changed.", ended_by: "Maya", ended_at: "2027-01-28T10:00:00Z" };
  vi.mocked(api.getEvent).mockResolvedValue({ ...WAITING, status: "ended", ending });
  fireEvent.click(end);
  const outcome = await screen.findByRole("region", { name: "Ended without an award" });
  expect(outcome.textContent).toContain("Plans changed.");
  expect(api.endEvent).toHaveBeenCalledExactlyOnceWith("evt-1", "Plans changed.");
});

const RUNNING: api.Review = {
  status: "running",
  asked_by: "Maya Lindqvist",
  at_work: "policy",
  stop_reason: null,
  turns: [
    {
      turn: 1,
      specialist: "cost",
      finding: "Mizuho leads by little.",
      citations: [{ id: "POL-6.2", title: "Recommendation" }],
      handover: { to: "supplier_risk", question: "Is Mizuho late often?" },
    },
    {
      turn: 2,
      specialist: "supplier_risk",
      finding: "It is rarely late.",
      citations: [],
      handover: { to: "policy", question: "May we award it?" },
    },
  ],
  shared_view: null,
  cost_usd: "0.0061",
};
const CONCLUDED: api.Review = {
  ...RUNNING,
  status: "concluded",
  at_work: null,
  turns: [
    ...RUNNING.turns,
    { turn: 3, specialist: "policy", finding: "We may.", citations: [], handover: null },
  ],
  shared_view: {
    supplier_name: "Kestrel",
    agrees_with_analyst: false,
    view: "Kestrel is safer.",
    would_change_it: "A later delivery.",
    disagreements: "Cost would still pay less.",
  },
};
const reviewPanel = () => screen.findByRole("region", { name: "Award review" });

it("lets those who may award ask for a review, and nobody else", async () => {
  for (const user of [MAYA, HELEN]) {
    open(user);
    fireEvent.click(await screen.findByRole("button", { name: "Review this award" }));
    await vi.waitFor(() => {
      expect(api.askForReview).toHaveBeenLastCalledWith("evt-1");
    });
    cleanup();
  }
  expect(api.askForReview).toHaveBeenCalledTimes(2);
  open({ ...MAYA, categories: ["tires"] });
  await screen.findByRole("region", { name: "Award" });
  expect(screen.queryByRole("region", { name: "Award review" })).toBeNull();
  cleanup();
  open(MAYA, { ...WAITING, offers: [] });
  await screen.findByRole("region", { name: "Award" });
  expect(screen.queryByRole("region", { name: "Award review" })).toBeNull();
});

it("shows a review as it happens, and the award can still be made", async () => {
  open(HELEN, { ...WAITING, review: RUNNING });
  const panel = await reviewPanel();
  expect(panel.textContent).toContain("Asked for by Maya Lindqvist");
  expect(panel.textContent).toContain("Route: Cost \u2192 Supplier risk");
  expect(panel.textContent).toContain("Mizuho leads by little.");
  expect(panel.textContent).toContain("Asked supplier risk: Is Mizuho late often?");
  expect(panel.textContent).toContain("$0.0061");
  expect(within(panel).getByRole("status").textContent.trim()).toBe(
    "Under reviewThe policy specialist is at work on turn 3.",
  );
  expect(panel.querySelectorAll(".working")).toHaveLength(1);
  expect(screen.queryByRole("button", { name: "Review this award" })).toBeNull();
  expect((await awardButton()).disabled).toBe(false);
});

it("keeps asking for the review's next turn until it ends", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    open(MAYA, { ...WAITING, review: RUNNING });
    await reviewPanel();
    vi.mocked(api.getEvent).mockResolvedValue({ ...WAITING, review: CONCLUDED });
    await vi.waitFor(
      async () => {
        expect((await reviewPanel()).textContent).toContain("Shared view reached");
      },
      { timeout: 4000 },
    );
    const asked = vi.mocked(api.getEvent).mock.calls.length;
    await vi.advanceTimersByTimeAsync(5000);
    expect(api.getEvent).toHaveBeenCalledTimes(asked);
  } finally {
    vi.useRealTimers();
  }
});

it("shows what the specialists concluded, and keeps it after the award", async () => {
  for (const status of ["waiting_for_award", "done"] as const) {
    open(MAYA, { ...WAITING, status, review: CONCLUDED });
    const panel = await reviewPanel();
    for (const text of [
      "Award to Kestrel. This disagrees with the analyst.",
      "Kestrel is safer.",
      "What would change it: A later delivery.",
      "Still disagreed on: Cost would still pay less.",
      "Route: Cost \u2192 Supplier risk \u2192 Policy",
      "3. Policy",
    ])
      expect(panel.textContent).toContain(text);
    expect(panel.querySelector(".working")).toBeNull();
    cleanup();
  }
});

it("says why a review stopped, and lets those who may ask have it try again", async () => {
  const review = {
    ...RUNNING,
    status: "stopped",
    at_work: null,
    stop_reason: "No answer.",
  } as const;
  open(MAYA, { ...WAITING, review });
  const panel = await reviewPanel();
  expect(panel.textContent).toContain("No answer.");
  fireEvent.click(within(panel).getByRole("button", { name: "Try again" }));
  await vi.waitFor(() => {
    expect(api.tryReviewAgain).toHaveBeenCalledExactlyOnceWith("evt-1");
  });
  cleanup();
  open({ ...MAYA, categories: [] }, { ...WAITING, review });
  expect(within(await reviewPanel()).queryByRole("button")).toBeNull();
});

it("says when the event was decided first", async () => {
  const review = { ...RUNNING, status: "not_finished", at_work: null } as const;
  open(MAYA, { ...WAITING, status: "done", review });
  const panel = await reviewPanel();
  expect(panel.textContent).toContain("decided before the review finished");
  expect(panel.textContent).toContain("Mizuho leads by little.");
});

it("says that the review didn't finish when the award is made during it", async () => {
  open(HELEN, { ...WAITING, review: RUNNING });
  const button = await awardButton();
  const review = { ...RUNNING, status: "not_finished", at_work: null } as const;
  vi.mocked(api.getEvent).mockResolvedValue({ ...WAITING, status: "done", review });
  fireEvent.click(button);
  const panel = await reviewPanel();
  await vi.waitFor(() => {
    expect(within(panel).getByRole("status").textContent.trim()).toBe("Not finished");
  });
  expect(api.approveAward).toHaveBeenCalledOnce();
});

it("says why the specialists ran out of turns, and what each of them cost", async () => {
  const review: api.Review = {
    ...RUNNING,
    status: "no_shared_view",
    asked_by: "Helen Okafor",
    at_work: null,
    stop_reason: "The review used all 8 turns.",
  };
  const costs = [
    { role: "cost", cost_usd: "0.0010" },
    { role: "supplier_risk", cost_usd: "0.0020" },
    { role: "policy", cost_usd: "0.0030" },
  ] as const;
  open(MAYA, { ...WAITING, review, costs: [...costs] });
  const panel = await reviewPanel();
  expect(within(panel).getByRole("status").textContent.trim()).toBe("No shared view");
  expect(panel.textContent).toContain("The review used all 8 turns.");
  expect(panel.textContent).toContain("Asked for by Helen Okafor");
  expect(within(panel).queryByRole("button")).toBeNull();
  for (const who of ["cost", "supplier risk", "policy"])
    expect(screen.getByText(`Award review, ${who}`)).toBeTruthy();
});

it("shows a shared view against any award", async () => {
  const shared_view = {
    supplier_name: null,
    agrees_with_analyst: true,
    view: "None of them will do.",
    would_change_it: "A new offer.",
    disagreements: "",
  };
  open(MAYA, { ...WAITING, review: { ...CONCLUDED, shared_view } });
  const { textContent } = await reviewPanel();
  expect(textContent).toContain("No award. This agrees with the analyst.");
  expect(textContent).toContain("Still disagreed on: Nothing");
});

it("offers no review once the event is decided", async () => {
  open(HELEN, { ...WAITING, status: "done" });
  await screen.findByRole("table", { name: "Total cost" });
  await screen.findByText(/Helen Okafor, /);
  expect(screen.queryByRole("button", { name: "Review this award" })).toBeNull();
});
