/** The backend's operations, one function for each. */
import { get, post } from "./connection";
import type { Amount } from "./format";

export type EventStatus = "waiting_for_rfq_approval" | "negotiating";
export type ThreadStatus =
  "waiting_for_supplier" | "quoted" | "negotiating" | "final_offer" | "walk_away" | "needs_manager";
/** How many times faster than real time an event waits for its suppliers. */
export const REAL_TIME = 1;
export const A_WEEK_IN_15_SECONDS = 40320;
export type ClockSpeed = typeof REAL_TIME | typeof A_WEEK_IN_15_SECONDS;
export type SupplierStatus = "active" | "blocked";

export interface User {
  id: string;
  name: string;
  role: string;
  categories: string[];
}

export interface EventSummary {
  id: string;
  title: string;
  category: string;
  status: EventStatus;
  manager_name: string;
  product: string;
  quantity: number;
  quote_deadline: string;
  delivery_by: string;
  budget_usd: Amount;
}

export interface Rfq {
  product: string;
  specs: Record<string, string | number | boolean>;
  quantity: number;
  required_certifications: string[];
  ship_to: string;
  delivery_by: string;
  quote_deadline: string;
  payment_terms_days: number;
  currency: string;
}

/** An event's simulated time, and how many times faster than real time it waits. */
export interface Clock {
  time: string;
  speed: ClockSpeed;
}

export interface SourcingEvent {
  id: string;
  title: string;
  category: string;
  status: EventStatus;
  manager_name: string;
  request: string;
  opens_on: string;
  clock: Clock;
  budget_usd: Amount;
  target_unit_price_usd: Amount;
  walk_away_unit_price_usd: Amount;
  floor_unit_price_usd: Amount;
  rfq: Rfq;
  threads: Thread[];
  negotiations: Negotiation[];
}

export interface Offer {
  unit_price: Amount;
  currency: string;
  quantity: number;
  incoterm: string;
  lead_time_days: number;
  payment_terms_days: number;
}

export interface Message {
  id: number;
  round: number;
  sender: "voltway" | "supplier";
  text: string;
  sent_at: string;
  delivered: boolean;
  offer: Offer | null;
}

export interface Thread {
  id: number;
  supplier_id: string;
  supplier_name: string;
  status: ThreadStatus;
  risk_reason: string | null;
  messages: Message[];
}

/** What the negotiator decided after a round's answer. Refused if it broke a rule. */
export interface Move {
  id: number;
  round: number;
  kind: "counteroffer" | "final_offer" | "walk_away";
  reason: string;
  refusal: string | null;
  decided_at: string;
  offer: Offer | null;
}

export interface Negotiation {
  thread_id: number;
  last_round: number;
  stop_reason: string | null;
  cost_usd: Amount;
  moves: Move[];
}

export interface Candidate {
  supplier: Supplier;
  needs_risk_reason: boolean;
  refusals: { section: string; reason: string }[];
}

export interface Invitation {
  supplier_id: string;
  risk_reason: string | null;
}

export interface Supplier {
  id: string;
  name: string;
  category: string;
  city: string;
  country: string;
  currency: string;
  incoterm: string;
  certifications: string[];
  monthly_capacity: number;
  min_order_quantity: number;
  lead_time_days: number;
  payment_terms_days: number;
  defect_rate_pct: string;
  risk_score: number;
  status: SupplierStatus;
  supplier_since: number;
  ratings: { quality: number; delivery: number; communication: number };
  contact_email: string;
}

export interface PurchaseOrder {
  id: string;
  product: string;
  ordered_on: string;
  quantity: number;
  currency: string;
  unit_price: Amount;
  total_usd: Amount;
  promised_on: string;
  delivered_on: string | null;
  units_rejected: number | null;
}

export interface SupplierProfile {
  supplier: Supplier;
  order_count: number;
  spend: { year: number; total_usd: Amount }[];
  late_pct: string | null;
  rejected_pct: string | null;
  recent_orders: PurchaseOrder[];
}

export const getMe = () => get<User>("/me");
export const listEvents = () => get<EventSummary[]>("/events");
export const getEvent = (eventId: string) =>
  get<SourcingEvent>(`/events/${encodeURIComponent(eventId)}`);
export const listCandidates = (eventId: string) =>
  get<Candidate[]>(`/events/${encodeURIComponent(eventId)}/candidates`);
export const approveRfq = (eventId: string, invitations: Invitation[]) =>
  post(`/events/${encodeURIComponent(eventId)}/approve-rfq`, { invitations });
export const setClockSpeed = (eventId: string, speed: ClockSpeed) =>
  post(`/events/${encodeURIComponent(eventId)}/clock-speed`, { speed });
export const resendMessage = (messageId: number) => post(`/messages/${String(messageId)}/resend`);
export const startNegotiation = (threadId: number) =>
  post(`/threads/${String(threadId)}/negotiation`);
export const tryAgain = (threadId: number) => post(`/threads/${String(threadId)}/try-again`);
export const listSuppliers = () => get<Supplier[]>("/suppliers");
export const getSupplier = (supplierId: string) =>
  get<SupplierProfile>(`/suppliers/${encodeURIComponent(supplierId)}`);
