import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import * as api from "./api";
import { App } from "./App";
import * as auth from "./auth";

vi.mock("./api");
vi.mock("./auth", () => ({ signIn: vi.fn(), signOut: vi.fn(), watchSignIn: vi.fn() }));

const EVENT: api.SourcingEvent = {
  id: "evt-1",
  title: "Hub motors",
  category: "motors",
  status: "waiting_for_rfq_approval",
  manager_name: "Tomas Rivera",
  request: "2,500 hub motors, please.",
  opens_on: "2027-01-18",
  clock: { time: "2027-01-18T09:00:00Z", speed: 40320 },
  stop_reason: null,
  questions: [],
  budget_usd: "295000.00",
  target_cost_per_unit_usd: "95.00",
  walk_away_cost_per_unit_usd: "112.00",
  floor_unit_price_usd: "65.00",
  rfq: {
    product: "hub-motor-250w",
    specs: { torque_nm: 45 },
    quantity: 2500,
    required_certifications: ["EN 15194"],
    ship_to: "Columbus, Ohio, US",
    delivery_by: "2027-05-14",
    quote_deadline: "2027-02-01",
    payment_terms_days: 45,
    currency: "USD",
    citations: [{ id: "SPEC-03", title: "Hub motor" }],
  },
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
const SUMMARY: api.EventSummary = {
  id: "evt-1",
  title: "Hub motors",
  category: "motors",
  status: "waiting_for_rfq_approval",
  is_stopped: false,
  manager_name: "Tomas Rivera",
  product: "hub-motor-250w",
  quantity: 2500,
  quote_deadline: "2027-02-01",
  delivery_by: "2027-05-14",
  budget_usd: "295000.00",
};
const SUPPLIER: api.Supplier = {
  id: "ardent-motors",
  name: "Ardent Motors",
  category: "motors",
  city: "Stuttgart",
  country: "DE",
  currency: "EUR",
  incoterm: "DAP",
  certifications: ["EN 15194"],
  monthly_capacity: 9000,
  min_order_quantity: 200,
  lead_time_days: 42,
  payment_terms_days: 60,
  defect_rate_pct: "0.20",
  risk_score: 14,
  status: "blocked",
  supplier_since: 2020,
  ratings: { quality: 4.8, delivery: 4.5, communication: 4.5 },
  contact_email: "sales@ardent-motors.example",
};
const TOMAS = {
  id: "tomas",
  name: "Tomas Rivera",
  role: "category_manager",
  categories: ["motors"],
};
const CANDIDATES: api.Candidate[] = ["Ardent", "Balaton", "Formosa", "Risky", "Barred"].map(
  (name) => ({
    supplier: { ...SUPPLIER, id: name.toLowerCase(), name },
    needs_risk_reason: name === "Risky",
    refusals: name === "Barred" ? [{ section: "POL-3.3", reason: "Blocked" }] : [],
  }),
);
const WAITING: api.SourcingEvent = {
  ...EVENT,
  status: "negotiating",
  threads: [
    {
      id: 1,
      supplier_id: "ardent",
      supplier_name: "Ardent",
      status: "waiting_for_supplier",
      risk_reason: null,
      left_out_reason: null,
      left_out_by: null,
      left_out_at: null,
      messages: [
        {
          id: 11,
          round: 1,
          sender: "voltway",
          text: "Please quote.",
          sent_at: "2026-12-30T12:00:00Z",
          delivered: false,
          offer: null,
        },
      ],
    },
  ],
};
const offer = (unit_price: api.Offer["unit_price"]): api.Offer => ({
  unit_price,
  currency: "USD",
  quantity: 2500,
  incoterm: "FOB",
  lead_time_days: 45,
  payment_terms_days: 45,
});
const said = (
  round: number,
  sender: api.Message["sender"],
  price?: api.Offer["unit_price"],
): api.Message => ({
  id: round * 10 + (sender === "supplier" ? 1 : 0),
  round,
  sender,
  text: `${sender} in round ${String(round)}`,
  sent_at: "2027-01-19T12:00:00Z",
  delivered: true,
  offer: price ? offer(price) : null,
});
const thread = (
  id: number,
  supplier_name: string,
  status: api.ThreadStatus,
  messages: api.Message[],
): api.Thread => ({
  id,
  supplier_id: supplier_name.toLowerCase(),
  supplier_name,
  status,
  risk_reason: null,
  left_out_reason: null,
  left_out_by: null,
  left_out_at: null,
  messages,
});
const OPENING = [said(1, "voltway"), said(1, "supplier", "128.00")];
const COUNTEROFFER: api.Move = {
  id: 1,
  round: 1,
  kind: "counteroffer",
  reason: "Anchor low.",
  refusal: null,
  decided_at: "2027-01-19T13:00:00Z",
  offer: offer("90.00"),
};
/** An event whose second supplier, Formosa, is negotiated with. */
const negotiating = (
  status: api.ThreadStatus,
  negotiation: Partial<api.Negotiation> = {},
): api.SourcingEvent => ({
  ...WAITING,
  threads: [
    thread(1, "Ardent", "negotiating", OPENING),
    thread(2, "Formosa", status, [
      ...OPENING,
      said(2, "voltway", "90.00"),
      said(2, "supplier", "110.00"),
    ]),
  ],
  negotiations: [
    { thread_id: 1, last_round: 6, stop_reason: null, cost_usd: "0", moves: [] },
    {
      thread_id: 2,
      last_round: 6,
      stop_reason: null,
      cost_usd: "0.0021",
      moves: [COUNTEROFFER],
      ...negotiation,
    },
  ],
});
const PROFILE: api.SupplierProfile = {
  supplier: SUPPLIER,
  order_count: 1,
  spend: [{ year: 2026, total_usd: "1000.10" }],
  late_pct: null,
  rejected_pct: null,
  recent_orders: [
    {
      id: "PO-2026-0001",
      product: "hub-motor-250w",
      ordered_on: "2026-12-01",
      quantity: 200,
      currency: "EUR",
      unit_price: "128.40",
      total_usd: "1000.10",
      promised_on: "2027-02-01",
      delivered_on: null,
      units_rejected: null,
    },
  ],
};

/** Opens the dashboard at a path. */
function open(path: string, signedIn = true) {
  window.history.pushState({}, "", path);
  vi.mocked(auth.watchSignIn).mockImplementation((report) => {
    report(signedIn ? "tomas" : null);
    return vi.fn();
  });
  render(<App />);
}

beforeEach(() => {
  vi.mocked(api.getMe).mockResolvedValue(TOMAS);
  vi.mocked(api.listEvents).mockResolvedValue([SUMMARY]);
  vi.mocked(api.getEvent).mockResolvedValue(EVENT);
  vi.mocked(api.listCandidates).mockResolvedValue(CANDIDATES);
  vi.mocked(api.listSuppliers).mockResolvedValue([SUPPLIER]);
  vi.mocked(api.getSupplier).mockResolvedValue(PROFILE);
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.resetAllMocks();
});

it("asks for a sign-in and loads nothing before it", () => {
  open("/events", false);
  expect(screen.getByRole("button", { name: "Sign in" })).toBeTruthy();
  expect(api.listEvents).not.toHaveBeenCalled();
});

it("opens on the events, with where each stands", async () => {
  open("/");
  const table = await screen.findByRole("table", { name: "Events" });
  expect(within(table).getByText("Waiting for RFQ approval")).toBeTruthy();
  expect(within(table).getByText("$295,000.00")).toBeTruthy();
  expect(await screen.findByText("Tomas Rivera, category manager")).toBeTruthy();
});

it("shows an event's RFQ apart from Voltway's own limits", async () => {
  vi.mocked(api.getMe).mockResolvedValue({ ...TOMAS, categories: [] });
  open("/events/evt-1");
  const rfq = await screen.findByRole("region", { name: "Request for quotation" });
  const limits = screen.getByRole("region", { name: "Limits" });
  expect(api.getEvent).toHaveBeenCalledWith("evt-1");
  expect(within(rfq).getByText("45 Nm")).toBeTruthy();
  expect(within(rfq).queryByText("$112.00")).toBeNull();
  expect(within(limits).getByText("$112.00")).toBeTruthy();
  expect(within(limits).getByText(/Confidential/)).toBeTruthy();
  expect(within(rfq).getByText("SPEC-03")).toBeTruthy();
});

it("marks a blocked supplier in the list", async () => {
  open("/suppliers");
  const table = await screen.findByRole("table", { name: "Suppliers" });
  expect(within(table).getByText("Blocked")).toBeTruthy();
  expect(within(table).getByText("Germany")).toBeTruthy();
});

it("shows a supplier's history, with a dash for what isn't known yet", async () => {
  open("/suppliers/ardent-motors");
  const risk = await screen.findByRole("region", { name: "Risk and quality" });
  expect(within(risk).getAllByText("-")).toHaveLength(2);
  expect(screen.getByText("Not yet")).toBeTruthy();
  expect(screen.getAllByText("$1,000.10")).toHaveLength(2);
});

it("says what went wrong when a page can't load", async () => {
  vi.mocked(api.getEvent).mockRejectedValue(new Error("There is no such event."));
  open("/events/evt-9");
  expect((await screen.findByRole("alert")).textContent).toBe("There is no such event.");
});

it("signs out", async () => {
  open("/events");
  const button = await screen.findByRole("button", { name: "Sign out" });
  act(() => {
    button.click();
  });
  expect(auth.signOut).toHaveBeenCalledOnce();
});

const approveButton = () => screen.findByRole<HTMLButtonElement>("button", { name: "Approve RFQ" });
/** Opens a supplier's negotiation from the table. */
async function openThread(name: string) {
  fireEvent.click(await screen.findByRole("button", { name }));
  return screen.findByRole("region", { name });
}

it("shows who qualifies, and why one doesn't", async () => {
  open("/events/evt-1");
  const table = await screen.findByRole("table", { name: "Suppliers in this category" });
  expect(within(table).getByText("Blocked (POL-3.3)")).toBeTruthy();
  expect(within(table).getAllByText("Yes")).toHaveLength(3);
  expect(within(table).getByText("Yes, but high-risk")).toBeTruthy();
});

it("can be approved again when the RFQ is refused, and says why", async () => {
  vi.mocked(api.approveRfq).mockRejectedValue(new Error("Refused (POL-3.1)."));
  open("/events/evt-1");
  const approve = await approveButton();
  fireEvent.click(approve);
  expect((await screen.findByRole("alert")).textContent).toBe("Refused (POL-3.1).");
  await vi.waitFor(() => {
    expect(approve.disabled).toBe(false);
  });
});

it.each([
  ["the director", { ...TOMAS, role: "procurement_director" }],
  ["another category's manager", { ...TOMAS, categories: ["tires"] }],
])("offers %s nothing to send", async (_who, user) => {
  vi.mocked(api.getMe).mockResolvedValue(user);
  open("/events/evt-1");
  await screen.findByRole("region", { name: "Request for quotation" });
  await screen.findByText(/Tomas Rivera, /);
  expect(screen.queryByRole("button", { name: "Approve RFQ" })).toBeNull();
  cleanup();
  vi.mocked(api.getEvent).mockResolvedValue(WAITING);
  open("/events/evt-1");
  await openThread("Ardent");
  await screen.findByText(/Tomas Rivera, /);
  expect(screen.queryByRole("button", { name: "Send again" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Leave out" })).toBeNull();
});

it("marks a message that wasn't delivered, and sends it again", async () => {
  vi.mocked(api.getEvent).mockResolvedValue(WAITING);
  vi.mocked(api.resendMessage).mockRejectedValueOnce(new Error("Can't be reached."));
  open("/events/evt-1");
  const thread = await openThread("Ardent");
  expect(within(thread).getByText("Not delivered yet")).toBeTruthy();
  const again = await within(thread).findByRole("button", { name: "Send again" });
  fireEvent.click(again);
  expect((await within(thread).findByRole("alert")).textContent).toBe("Can't be reached.");
  await vi.waitFor(() => {
    expect((again as HTMLButtonElement).disabled).toBe(false);
  });
  const loads = vi.mocked(api.getEvent).mock.calls.length;
  fireEvent.click(again);
  expect((again as HTMLButtonElement).disabled).toBe(true);
  await vi.waitFor(() => {
    expect(vi.mocked(api.getEvent).mock.calls.length).toBe(loads + 1);
  });
  expect(api.resendMessage).toHaveBeenLastCalledWith(11);
});

it("says so when it can't tell who is signed in", async () => {
  vi.mocked(api.getMe).mockRejectedValue(new Error("Something went wrong."));
  open("/events/evt-1");
  expect((await screen.findByRole("alert")).textContent).toBe("Something went wrong.");
});

it("can't be approved twice while the event reloads", async () => {
  open("/events/evt-1");
  const approve = await approveButton();
  let show: (event: api.SourcingEvent) => void = () => undefined;
  vi.mocked(api.getEvent).mockReturnValue(new Promise((resolve) => (show = resolve)));
  const loads = vi.mocked(api.getEvent).mock.calls.length;
  fireEvent.click(approve);
  expect(approve.disabled).toBe(true);
  await vi.waitFor(() => {
    expect(vi.mocked(api.getEvent).mock.calls.length).toBe(loads + 1);
  });
  await act(() => Promise.resolve());
  expect(approve.disabled).toBe(true);
  act(() => {
    show(WAITING);
  });
  expect(await screen.findByRole("table", { name: "Negotiations" })).toBeTruthy();
});

it("shows what really happened when an approval fails", async () => {
  open("/events/evt-1");
  const approve = await approveButton();
  vi.mocked(api.approveRfq).mockRejectedValue(new Error("This event has already moved on."));
  vi.mocked(api.getEvent).mockResolvedValue(WAITING);
  fireEvent.click(approve);
  expect(await screen.findByRole("table", { name: "Negotiations" })).toBeTruthy();
});

it("waits for the scout, then shows its reasons for and against", async () => {
  vi.mocked(api.getEvent).mockResolvedValue({ ...EVENT, status: "shortlisting" });
  open("/events/evt-1");
  expect(await screen.findByText(/The scout is choosing/)).toBeTruthy();
  cleanup();
  const entry = {
    supplier_id: "ardent",
    supplier_name: "Ardent",
    is_chosen: true,
    reason: "Fast.",
  };
  const other = { ...entry, supplier_id: "risky", supplier_name: "Risky", is_chosen: false };
  vi.mocked(api.getEvent).mockResolvedValue({ ...WAITING, shortlist: [entry, other] });
  open("/events/evt-1");
  const shortlist = await screen.findByRole("region", { name: "Shortlist" });
  expect(within(shortlist).getByText("Invited")).toBeTruthy();
  expect(within(shortlist).getByText("Not invited")).toBeTruthy();
  expect(within(shortlist).getAllByText("Fast.")).toHaveLength(2);
});

it("shows every negotiation side by side", async () => {
  vi.mocked(api.getEvent).mockResolvedValue(negotiating("needs_manager", { stop_reason: "No." }));
  open("/events/evt-1");
  const table = await screen.findByRole("table", { name: "Negotiations" });
  const [, ardent, formosa] = within(table)
    .getAllByRole("row")
    .map((row) => [...row.querySelectorAll("td")].map((cell) => cell.textContent.trim()));
  const turn = "Negotiator's turn";
  expect(ardent).toEqual(["Ardent", turn, "1 of 6", "-", "$128.00", "Net 45 days", "$0.0000"]);
  const stopped = "Stopped, needs the category manager";
  expect(formosa).toEqual([
    "Formosa",
    stopped,
    "2 of 6",
    "$90.00",
    "$110.00",
    "Net 45 days",
    "$0.0021",
  ]);
  expect(screen.queryByRole("region", { name: "Formosa" })).toBeNull();
  const opener = screen.getByRole("button", { name: "Formosa" });
  await openThread("Formosa");
  expect(opener.getAttribute("aria-expanded")).toBe("true");
  fireEvent.click(opener);
  expect(screen.queryByRole("region", { name: "Formosa" })).toBeNull();
});

it("leaves a supplier out, with a reason", async () => {
  vi.mocked(api.getEvent).mockResolvedValue(negotiating("waiting_for_supplier"));
  open("/events/evt-1");
  const panel = await openThread("Formosa");
  const button = await within(panel).findByRole<HTMLButtonElement>("button", { name: "Leave out" });
  expect(button.disabled).toBe(true);
  fireEvent.change(within(panel).getByLabelText(/Reason for leaving/), {
    target: { value: "Too slow." },
  });
  const after = negotiating("left_out");
  const threads = after.threads.map((t) => ({
    ...t,
    left_out_reason: "Too slow.",
    left_out_by: "Tomas Rivera",
    left_out_at: "2027-01-20T10:00:00Z",
  }));
  vi.mocked(api.getEvent).mockResolvedValue({ ...after, threads });
  fireEvent.click(button);
  expect(await within(panel).findByText("Left out: Too slow.")).toBeTruthy();
  expect(within(panel).getByText(/^Tomas Rivera, Jan 20, 2027/)).toBeTruthy();
  expect(api.leaveOut).toHaveBeenCalledExactlyOnceWith(2, "Too slow.");
  expect(within(panel).queryByRole("button", { name: "Leave out" })).toBeNull();
});

it("checks for quotes until every supplier has answered", async () => {
  vi.useFakeTimers();
  const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
  vi.mocked(api.getEvent).mockResolvedValue(WAITING);
  open("/events/evt-1");
  await wait(0);
  expect(screen.getByText(/have quoted/).textContent).toBe("0 of 1 suppliers have quoted.");
  const quoted = [thread(1, "Ardent", "final_offer", OPENING)];
  vi.mocked(api.getEvent).mockResolvedValue({ ...WAITING, threads: quoted });
  await wait(2000);
  expect(screen.getByText(/have quoted/).textContent).toBe("1 of 1 suppliers have quoted.");
  const loads = vi.mocked(api.getEvent).mock.calls.length;
  await wait(10000);
  expect(vi.mocked(api.getEvent).mock.calls.length).toBe(loads);
});

it("shows the event's own date, and lets only its manager change the speed", async () => {
  open("/events/evt-1");
  const clock = await screen.findByRole("region", { name: "Event clock" });
  expect(within(clock).getByText("Jan 18, 2027, 9:00 AM")).toBeTruthy();
  const slower = await within(clock).findByRole("button", { name: "Switch to real time" });
  vi.mocked(api.getEvent).mockResolvedValue({ ...EVENT, clock: { ...EVENT.clock, speed: 1 } });
  fireEvent.click(slower);
  await within(clock).findByRole("button", { name: "Switch to a week in 15 seconds" });
  expect(api.setClockSpeed).toHaveBeenCalledExactlyOnceWith("evt-1", 1);
  cleanup();
  vi.mocked(api.getMe).mockResolvedValue({ ...TOMAS, role: "procurement_director" });
  open("/events/evt-1");
  await screen.findByText("Waits for suppliers at real time");
  await screen.findByText(/Tomas Rivera, procurement director/);
  expect(screen.queryByRole("button", { name: /Switch to/ })).toBeNull();
});

const formosa = () => openThread("Formosa");

it("offers no one but the manager another try", async () => {
  vi.mocked(api.getEvent).mockResolvedValue(
    negotiating("needs_manager", { stop_reason: "The model failed." }),
  );
  vi.mocked(api.getMe).mockResolvedValue({ ...TOMAS, role: "procurement_director" });
  open("/events/evt-1");
  await screen.findByText(/Tomas Rivera, procurement director/);
  expect(within(await formosa()).getByText("The model failed.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

it("follows a negotiation, with our own reasons apart from the messages", async () => {
  vi.mocked(api.getEvent).mockResolvedValue(negotiating("waiting_for_supplier"));
  open("/events/evt-1");
  const panel = await formosa();
  expect(within(panel).getByText("Round 2 of 6")).toBeTruthy();
  expect(within(panel).getByText("Waiting for supplier")).toBeTruthy();
  const prices = within(panel).getByRole("table", { name: "Prices by round" });
  expect(
    within(prices)
      .getAllByRole("row")
      .map((row) => row.textContent),
  ).toEqual(["RoundOursTheirs", "1-$128.00", "2$90.00$110.00"]);
  expect(within(panel).getByText("$0.0021")).toBeTruthy();
  const reason = within(panel).getByText("Anchor low.").parentElement;
  expect(reason?.textContent).toContain("Ours alone, never sent");
  expect(screen.getByText(/have quoted/).textContent).toBe("2 of 2 suppliers have quoted.");
  expect(within(panel).getByText("Unit price").nextSibling?.textContent).toBe("$110.00");
});

it("says how far the negotiations have got, and pulses only while an agent works", async () => {
  const beside = (status: api.ThreadStatus): api.SourcingEvent => {
    const event = negotiating(status);
    const [, formosa] = event.threads as [api.Thread, api.Thread];
    const ardent = thread(1, "Ardent", "final_offer", OPENING);
    return { ...event, status: "negotiating", threads: [ardent, formosa] };
  };
  vi.mocked(api.getEvent).mockResolvedValue(beside("negotiating"));
  open("/events/evt-1");
  const progress = (await screen.findByText(/negotiations finished/)).parentElement;
  expect(progress?.textContent).toBe(
    "1 of 2 negotiations finished. Negotiating with Formosa, round 2 of 6.",
  );
  const mark = (words: string) => screen.getByText(words).parentElement?.className;
  expect(mark("Negotiator's turn")).toContain("working");
  expect(mark("Final offer")).not.toContain("working");
  cleanup();
  vi.mocked(api.getEvent).mockResolvedValue(beside("needs_manager"));
  open("/events/evt-1");
  const stopped = (await screen.findByText(/negotiations finished/)).parentElement;
  expect(stopped?.textContent).toBe(
    "1 of 2 negotiations finished. Stopped until the category manager acts: Formosa.",
  );
  const marks = screen.getAllByText("Stopped, needs the category manager");
  expect(marks.map((each) => each.parentElement?.className)).toEqual(
    Array(2).fill("mark raspberry"), // The event's own, and its supplier's
  );
  cleanup();
  const waiting = beside("waiting_for_supplier");
  vi.mocked(api.getEvent).mockResolvedValue(waiting);
  open("/events/evt-1");
  expect(await screen.findByText(/Waiting for suppliers to answer/)).toBeTruthy();
  expect(mark("Waiting for supplier")).not.toContain("working");
  cleanup();
  vi.mocked(api.getEvent).mockResolvedValue({ ...waiting, status: "analyzing" });
  open("/events/evt-1");
  await screen.findByRole("table", { name: "Negotiations" });
  expect(screen.queryByText(/negotiations finished/)).toBeNull();
  expect(mark("Comparing offers")).toContain("working");
  cleanup();
  const failed = { ...waiting, status: "analyzing", stop_reason: "The model failed." } as const;
  vi.mocked(api.getEvent).mockResolvedValue(failed);
  open("/events/evt-1");
  await screen.findByText("The model failed.");
  expect(mark("Stopped, needs the category manager")).not.toContain("working");
});

it("says how a negotiation ended", async () => {
  const last: api.Move = { ...COUNTEROFFER, id: 2, round: 2, offer: null, reason: "Good enough." };
  const moves: api.Move[] = [COUNTEROFFER, { ...last, kind: "final_offer" }];
  vi.mocked(api.getEvent).mockResolvedValue(negotiating("final_offer", { moves }));
  open("/events/evt-1");
  const panel = await formosa();
  expect(within(panel).getByText(/Nothing is accepted yet/).parentElement?.textContent).toContain(
    "Good enough.",
  );
  cleanup();
  vi.mocked(api.getEvent).mockResolvedValue(negotiating("walk_away"));
  open("/events/evt-1");
  await formosa();
  expect(screen.getByText(/recommends walking away/)).toBeTruthy();
});

it("shows a supplier that withdrew, with its last offer", async () => {
  const event = negotiating("withdrawn");
  const messages = [...OPENING, said(2, "voltway", "60.00"), said(2, "supplier")];
  vi.mocked(api.getEvent).mockResolvedValue({
    ...event,
    threads: [thread(2, "Formosa", "withdrawn", messages)],
  });
  open("/events/evt-1");
  const row = (await screen.findByRole("button", { name: "Formosa" })).closest("tr");
  expect(row?.textContent).toContain("Supplier withdrew");
  expect(row?.textContent).toContain("$128.00");
  const panel = await formosa();
  expect(within(panel).getByText("The supplier has ended the negotiation.")).toBeTruthy();
  expect(within(panel).getByText("The supplier's latest offer")).toBeTruthy();
});

it("shows why a negotiation stopped, and tries again", async () => {
  const refused = { ...COUNTEROFFER, refusal: "Above the walk-away price (POL-4.2)." };
  vi.mocked(api.getEvent).mockResolvedValue(
    negotiating("needs_manager", { stop_reason: "Two moves broke a rule.", moves: [refused] }),
  );
  open("/events/evt-1");
  const panel = await formosa();
  expect(within(panel).getByText("Two moves broke a rule.")).toBeTruthy();
  expect(within(panel).getByText(/Refused: Above the walk-away price/)).toBeTruthy();
  const again = await within(panel).findByRole("button", { name: "Try again" });
  vi.mocked(api.getEvent).mockResolvedValue(negotiating("negotiating"));
  fireEvent.click(again);
  expect(await screen.findByText("Negotiator's turn")).toBeTruthy();
  expect(api.tryAgain).toHaveBeenCalledExactlyOnceWith(2);
});

it("can try one again while another runs", async () => {
  const stopped = negotiating("needs_manager", { stop_reason: "The model failed." });
  vi.mocked(api.getEvent).mockResolvedValue(stopped);
  open("/events/evt-1");
  expect(await screen.findByText("Negotiator's turn")).toBeTruthy();
  expect(await within(await formosa()).findByRole("button", { name: "Try again" })).toBeTruthy();
});
