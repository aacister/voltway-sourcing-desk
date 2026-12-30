import { act, cleanup, render, screen, within } from "@testing-library/react";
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
  budget_usd: "295000.00",
  target_unit_price_usd: "95.00",
  walk_away_unit_price_usd: "112.00",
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
  },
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
  vi.mocked(api.getMe).mockResolvedValue({
    id: "t",
    name: "Tomas Rivera",
    role: "category_manager",
  });
  vi.mocked(api.listEvents).mockResolvedValue([{ ...EVENT, ...EVENT.rfq }]);
  vi.mocked(api.getEvent).mockResolvedValue(EVENT);
  vi.mocked(api.listSuppliers).mockResolvedValue([SUPPLIER]);
  vi.mocked(api.getSupplier).mockResolvedValue(PROFILE);
});
afterEach(() => {
  cleanup();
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
  open("/events/evt-1");
  const rfq = await screen.findByRole("region", { name: "Request for quotation" });
  const limits = screen.getByRole("region", { name: "Limits" });
  expect(api.getEvent).toHaveBeenCalledWith("evt-1");
  expect(within(rfq).getByText("45 Nm")).toBeTruthy();
  expect(within(rfq).queryByText("$112.00")).toBeNull();
  expect(within(limits).getByText("$112.00")).toBeTruthy();
  expect(within(limits).getByText(/Confidential/)).toBeTruthy();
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
