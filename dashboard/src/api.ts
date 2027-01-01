/** The backend's operations, one function for each. */
import { create, get, post } from "./connection";
import type { Amount } from "./format";

export type EventStatus =
  | "planning"
  | "needs_details"
  | "waiting_for_rfq_approval"
  | "shortlisting"
  | "negotiating"
  | "analyzing"
  | "waiting_for_award"
  | "done"
  | "ended";
export type ThreadStatus =
  | "waiting_for_supplier"
  | "negotiating"
  | "final_offer"
  | "walk_away"
  | "withdrawn"
  | "needs_manager"
  | "left_out";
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
  /** Whether the agents' work has stopped, on the event or on one of its negotiations. */
  is_stopped: boolean;
  manager_name: string;
  product: string | null;
  quantity: number | null;
  quote_deadline: string | null;
  delivery_by: string | null;
  budget_usd: Amount | null;
}

/** What an RFQ asks for, apart from the product. */
export interface Terms {
  specs: Record<string, string | number | boolean>;
  quantity: number;
  required_certifications: string[];
  ship_to: string;
  delivery_by: string;
  quote_deadline: string;
  payment_terms_days: number;
}

/** A section of the policy or the spec library. */
export interface Citation {
  id: string;
  title: string;
}

export interface Rfq extends Terms {
  product: string;
  currency: string;
  /** The sections that the planner worked from. */
  citations: Citation[];
}

/** What an event may spend. No supplier may learn any of it. */
export interface Prices {
  budget_usd: Amount;
  target_cost_per_unit_usd: Amount;
  walk_away_cost_per_unit_usd: Amount;
  floor_unit_price_usd: Amount;
}

/** What the planner asked the category manager. */
export interface Question {
  id: number;
  question: string;
  answer: string | null;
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
  stop_reason: string | null;
  questions: Question[];
  budget_usd: Amount | null;
  target_cost_per_unit_usd: Amount | null;
  walk_away_cost_per_unit_usd: Amount | null;
  floor_unit_price_usd: Amount | null;
  rfq: Rfq | null;
  shortlist: ShortlistEntry[];
  threads: Thread[];
  negotiations: Negotiation[];
  /** The final offers, the lowest total cost first. Empty until every negotiation is over. */
  offers: ComparedOffer[];
  is_near_tie: boolean;
  is_sole_source: boolean;
  recommendation: Recommendation | null;
  award: Award | null;
  ending: { reason: string; ended_by: string; ended_at: string } | null;
  costs: { role: string; cost_usd: Amount }[];
}

/** A final offer, its total cost in US dollars, and each rate it was worked out from. */
export interface ComparedOffer {
  rank: number;
  supplier_id: string;
  supplier_name: string;
  country: string;
  offer: Offer;
  price: Amount;
  freight: Amount;
  duty: Amount;
  quality_risk: Amount;
  payment_credit: Amount;
  total: Amount;
  per_unit: Amount;
  chargeable_weight_kg: string;
  freight_usd_per_kg: Amount;
  freight_effective_from: string;
  duty_rate_pct: string;
  duty_effective_from: string;
  defect_rate_pct: string;
  more_than_first: Amount;
  more_than_first_pct: string;
  /** Whether its price is over the category manager's approval limit. */
  needs_director: boolean;
}

/** What the analyst recommends. No supplier means no award. */
export interface Recommendation {
  supplier_id: string | null;
  supplier_name: string | null;
  explanation: string;
  citations: Citation[];
}

export interface Award {
  supplier_id: string;
  supplier_name: string;
  reason: string | null;
  sole_source_reason: string | null;
  approved_by: string;
  approved_at: string;
}

/** A supplier to award to, with the reasons that some awards need. */
export type AwardChoice = Pick<Award, "supplier_id" | "reason" | "sole_source_reason">;

/** A supplier that qualified, and why the scout chose it or left it out. */
export interface ShortlistEntry {
  supplier_id: string;
  supplier_name: string;
  is_chosen: boolean;
  reason: string;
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
  left_out_reason: string | null;
  left_out_by: string | null;
  left_out_at: string | null;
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

/** The RFQ and prices exactly as the category manager approves them. */
export interface Approval {
  terms: Terms;
  prices: Prices;
  few_suppliers_reason: string | null;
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
export const startEvent = (category: string, request: string) =>
  create<{ id: string }>("/events", { category, request });
export const answerQuestion = (eventId: string, questionId: number, answer: string) =>
  post(`/events/${encodeURIComponent(eventId)}/questions/${String(questionId)}/answer`, { answer });
export const tryEventAgain = (eventId: string) =>
  post(`/events/${encodeURIComponent(eventId)}/try-again`);
/** Lists the suppliers in an event's category, and which qualify for what `asked` holds. */
export const listCandidates = (eventId: string, asked: string) =>
  get<Candidate[]>(`/events/${encodeURIComponent(eventId)}/candidates?${asked}`);
export const approveRfq = (eventId: string, approval: Approval) =>
  post(`/events/${encodeURIComponent(eventId)}/approve-rfq`, approval);
export const approveAward = (eventId: string, choice: AwardChoice) =>
  post(`/events/${encodeURIComponent(eventId)}/award`, choice);
export const endEvent = (eventId: string, reason: string) =>
  post(`/events/${encodeURIComponent(eventId)}/end`, { reason });
export const setClockSpeed = (eventId: string, speed: ClockSpeed) =>
  post(`/events/${encodeURIComponent(eventId)}/clock-speed`, { speed });
export const resendMessage = (messageId: number) => post(`/messages/${String(messageId)}/resend`);
export const tryAgain = (threadId: number) => post(`/threads/${String(threadId)}/try-again`);
export const leaveOut = (threadId: number, reason: string) =>
  post(`/threads/${String(threadId)}/leave-out`, { reason });
export const listSuppliers = () => get<Supplier[]>("/suppliers");
export const getSupplier = (supplierId: string) =>
  get<SupplierProfile>(`/suppliers/${encodeURIComponent(supplierId)}`);
