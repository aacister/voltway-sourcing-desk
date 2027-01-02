import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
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
const RFQ: api.Rfq = {
  product: "cell-21700",
  specs: { capacity_mah: 5000, puncture_layer: true, Format: "21700 lithium-ion" },
  quantity: 20000,
  required_certifications: ["UN 38.3"],
  ship_to: "Columbus, Ohio, US",
  delivery_by: "2027-05-31",
  quote_deadline: "2027-01-14",
  payment_terms_days: 45,
  currency: "USD",
  citations: [{ id: "POL-2.3", title: "Required certifications" }],
};
const PLANNING: api.SourcingEvent = {
  id: "evt-1",
  title: "New battery cells request",
  category: "battery_cells",
  status: "planning",
  manager_name: "Maya Lindqvist",
  request: "21700 cells, please.",
  opens_on: "2026-12-31",
  clock: { time: "2026-12-31T09:00:00Z", speed: 40320 },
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
  offers: [],
  is_near_tie: false,
  is_sole_source: false,
  recommendation: null,
  review: null,
  award: null,
  ending: null,
  costs: [],
};
const ASKED: api.SourcingEvent = {
  ...PLANNING,
  status: "needs_details",
  questions: [
    { id: 1, question: "Which cell?", answer: "21700" },
    { id: 2, question: "How many?", answer: null },
  ],
};
const PLANNED: api.SourcingEvent = {
  ...PLANNING,
  status: "waiting_for_rfq_approval",
  budget_usd: "56000.00",
  target_cost_per_unit_usd: "2.50",
  walk_away_cost_per_unit_usd: "2.80",
  floor_unit_price_usd: "1.92",
  rfq: RFQ,
};
const candidates = (qualifying: number): api.Candidate[] =>
  ["Hanbit", "Mizuho", "Solenne"].map((name, index) => ({
    supplier: {
      id: name.toLowerCase(),
      name,
      category: "battery_cells",
      city: "Busan",
      country: "KR",
      currency: "KRW",
      incoterm: "FOB",
      certifications: ["UN 38.3"],
      monthly_capacity: 9000,
      min_order_quantity: 200,
      lead_time_days: 42,
      payment_terms_days: 60,
      defect_rate_pct: "0.20",
      risk_score: 14,
      status: "active",
      supplier_since: 2020,
      ratings: { quality: 4.8, delivery: 4.5, communication: 4.5 },
      contact_email: "sales@hanbit.example",
    },
    needs_risk_reason: false,
    refusals: index < qualifying ? [] : [{ section: "POL-3.2", reason: "Minimum order" }],
  }));

/** Opens the dashboard at a path, with the event as it stands. */
function open(event: api.SourcingEvent, path = "/events/evt-1") {
  vi.mocked(api.getEvent).mockResolvedValue(event);
  window.history.pushState({}, "", path);
  render(<App />);
}

const button = (name: string) => screen.findByRole<HTMLButtonElement>("button", { name });
const type = (label: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => {
  vi.mocked(auth.watchSignIn).mockImplementation((report) => {
    report("maya");
    return vi.fn();
  });
  vi.mocked(api.getMe).mockResolvedValue(MAYA);
  vi.mocked(api.listEvents).mockResolvedValue([]);
  vi.mocked(api.listCandidates).mockResolvedValue(candidates(3));
});
afterEach(() => {
  vi.useRealTimers();
  cleanup();
  vi.resetAllMocks();
});

it("starts an event from a typed request, and opens it", async () => {
  vi.mocked(api.startEvent).mockResolvedValue({ id: "evt-1" });
  open(PLANNING, "/events");
  const start = await button("Start event");
  expect(start.disabled).toBe(true);
  expect(screen.queryByLabelText("Category")).toBeNull();
  type(/What do you need/, "5,000 cells");
  fireEvent.click(start);
  expect(await screen.findByText(/The planner is turning/)).toBeTruthy();
  expect(api.startEvent).toHaveBeenCalledWith("battery_cells", "5,000 cells");
});

it("lets a manager of two categories choose, and the director start nothing", async () => {
  vi.mocked(api.getMe).mockResolvedValue({ ...MAYA, categories: ["motors", "frames"] });
  open(PLANNING, "/events");
  expect((await screen.findByLabelText<HTMLSelectElement>("Category")).value).toBe("motors");
  cleanup();
  vi.mocked(api.getMe).mockResolvedValue({ ...MAYA, role: "procurement_director" });
  open(PLANNING, "/events");
  await screen.findByText(/Maya Lindqvist, /);
  expect(screen.queryByRole("button", { name: "Start event" })).toBeNull();
});

it("marks the events that need someone, and leaves out what isn't planned", async () => {
  const summary = { ...PLANNING, is_stopped: false, product: null, quantity: null };
  const planning = { ...summary, quote_deadline: null, delivery_by: null };
  vi.mocked(api.listEvents).mockResolvedValue([
    { ...planning, id: "a", status: "needs_details" },
    { ...planning, id: "b", is_stopped: true },
  ]);
  open(PLANNING, "/events");
  const table = await screen.findByRole("table", { name: "Events" });
  expect(within(table).getByText("Needs an answer")).toBeTruthy();
  expect(within(table).getByText("Stopped, needs the category manager")).toBeTruthy();
  expect(within(table).getAllByText("-")).toHaveLength(10);
});

it("keeps the list up to date while an event is negotiating", async () => {
  vi.useFakeTimers();
  const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
  const unplanned = { product: null, quantity: null, quote_deadline: null, delivery_by: null };
  const summary = { ...PLANNING, ...unplanned, is_stopped: false };
  vi.mocked(api.listEvents).mockResolvedValue([{ ...summary, status: "negotiating" }]);
  open(PLANNING, "/events");
  await wait(0);
  vi.mocked(api.listEvents).mockResolvedValue([{ ...summary, status: "waiting_for_award" }]);
  await wait(2000);
  expect(screen.getByText("Waiting for award")).toBeTruthy();
});

it("puts the planner's question to the manager, and sends the answer", async () => {
  open(ASKED);
  const question = await screen.findByRole("region", { name: "The planner needs to know" });
  expect(within(question).getByText("How many?")).toBeTruthy();
  expect(within(question).queryByText("Which cell?")).toBeNull();
  type("Your answer", "20,000");
  vi.mocked(api.getEvent).mockResolvedValue(PLANNED);
  fireEvent.click(await button("Send answer"));
  expect(await button("Approve RFQ")).toBeTruthy();
  expect(api.answerQuestion).toHaveBeenCalledWith("evt-1", 2, "20,000");
});

it("says why planning stopped, and tries again", async () => {
  open({ ...PLANNING, stop_reason: "The model couldn't be reached." });
  expect(await screen.findByText("The model couldn't be reached.")).toBeTruthy();
  fireEvent.click(await button("Try again"));
  expect(api.tryEventAgain).toHaveBeenCalledWith("evt-1");
});

it("approves exactly the RFQ and prices on the page", async () => {
  open(PLANNED);
  await screen.findByText("Hanbit");
  type("Quantity", "25000");
  type("Capacity, mAh", "4800");
  fireEvent.click(screen.getByLabelText("Puncture layer"));
  type(/^Certifications/, "UN 38.3, IEC 62133-2,");
  type(/^Walk-away/, "2.90");
  fireEvent.click(await button("Approve RFQ"));
  const terms = {
    specs: { capacity_mah: 4800, puncture_layer: false, Format: "21700 lithium-ion" },
    quantity: 25000,
    required_certifications: ["UN 38.3", "IEC 62133-2"],
    ship_to: "Columbus, Ohio, US",
    delivery_by: "2027-05-31",
    quote_deadline: "2027-01-14",
    payment_terms_days: 45,
  };
  expect(api.listCandidates).toHaveBeenLastCalledWith(
    "evt-1",
    "quantity=25000&delivery_by=2027-05-31&quote_deadline=2027-01-14" +
      "&required_certifications=UN+38.3&required_certifications=IEC+62133-2",
  );
  expect(api.approveRfq).toHaveBeenCalledWith("evt-1", {
    terms,
    prices: {
      budget_usd: "72500.00",
      target_cost_per_unit_usd: "2.50",
      walk_away_cost_per_unit_usd: "2.90",
      floor_unit_price_usd: "1.92",
    },
    few_suppliers_reason: null,
  });
});

it("can't be approved with a blank field", async () => {
  open({ ...PLANNED, floor_unit_price_usd: null });
  await screen.findByText("Hanbit");
  const approve = await button("Approve RFQ");
  expect(approve.disabled).toBe(true);
  type(/^Floor/, "1.92");
  expect(approve.disabled).toBe(false);
  type("Quantity", "");
  await screen.findByText(/Fill in every field/);
  expect(approve.disabled).toBe(true);
  type("Quantity", "20000");
  await vi.waitFor(() => {
    expect(approve.disabled).toBe(false);
  });
});

it("asks for a reason when too few qualify, and can't go on when none do", async () => {
  vi.mocked(api.listCandidates).mockResolvedValue(candidates(2));
  open(PLANNED);
  await screen.findByText("Hanbit");
  const approve = await button("Approve RFQ");
  expect(approve.disabled).toBe(true);
  type(/^Reason for going on when only 2/, "Nobody else can");
  fireEvent.click(approve);
  expect(vi.mocked(api.approveRfq).mock.calls[0]?.[1].few_suppliers_reason).toBe("Nobody else can");
  vi.mocked(api.listCandidates).mockResolvedValue(candidates(0));
  type("Quantity", "1");
  expect(await screen.findByText(/No supplier qualifies/)).toBeTruthy();
  expect((await button("Approve RFQ")).disabled).toBe(true);
});

it("keeps a suggested budget in step with the quantity and walk-away cost", async () => {
  open(PLANNED);
  const budget = await screen.findByLabelText<HTMLInputElement>(/^Budget/);
  type("Quantity", "200000");
  expect(budget.value).toBe("560000.00");
  type("Quantity", "");
  type("Quantity", "1000");
  type(/^Walk-away/, "2.9");
  expect(budget.value).toBe("2900.00");
  type(/^Budget/, "5000");
  type("Quantity", "2000");
  expect(budget.value).toBe("5000");
});

it("lists the suppliers again only when who qualifies may change", async () => {
  open(PLANNED);
  await screen.findByText("Hanbit");
  type("Deliver to", "Dayton, Ohio, US");
  type(/^Target/, "2.40");
  expect(api.listCandidates).toHaveBeenCalledOnce();
  type("Quantity", "");
  expect(await screen.findByText(/Fill in every field/)).toBeTruthy();
  expect(screen.queryByText(/No supplier qualifies/)).toBeNull();
  expect(api.listCandidates).toHaveBeenCalledOnce();
});
