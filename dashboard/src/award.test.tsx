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
