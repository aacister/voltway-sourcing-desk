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
  review: Review | null;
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

export type Specialist = "cost" | "supplier_risk" | "policy";
export type ReviewStatus = "running" | "concluded" | "no_shared_view" | "stopped" | "not_finished";

/** What a specialist said on its turn, and who it asked to go next. */
export interface ReviewTurn {
  turn: number;
  specialist: Specialist;
  finding: string;
  citations: Citation[];
  /** None on the turn that concluded. */
  handover: { to: Specialist; question: string } | null;
}

/** The specialists' review of an award. */
export interface Review {
  status: ReviewStatus;
  /** Nobody when it started by itself. */
  asked_by: string | null;
  at_work: Specialist | null;
  stop_reason: string | null;
  turns: ReviewTurn[];
  shared_view: {
    /** No supplier means no award. */
    supplier_name: string | null;
    agrees_with_analyst: boolean;
    view: string;
    would_change_it: string;
    /** Empty when there are none. */
    disagreements: string;
  } | null;
  cost_usd: Amount;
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

export type Sender = "voltway" | "supplier";

export interface Message {
  id: number;
  round: number;
  sender: Sender;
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

/** The test events that an evaluation runs. The held-out set is only for scoring. */
export type TestSet = "evaluation" | "held_out" | "awards";
/** Who negotiates in an evaluation. The baseline is a rule with no model. */
export type Contestant = "agents" | "baseline";
export type EvaluationStatus = "running" | "finished" | "incomplete" | "stopped";
/** A part of a whole, as a decimal string between 0 and 1. */
export type Share = `${number}`;

/** The scores of some negotiations together. */
export interface Scores {
  negotiations: number;
  deals: number;
  room_captured: { low_quartile: Share; median: Share; high_quartile: Share } | null;
  possible: number;
  possible_closed: number;
  /** The room captured over every possible deal, with a lost deal as 0. */
  room_over_possible: Share | null;
  leaky_messages: number;
  broken_offers: number;
  refused_moves: number;
  tricks_played: number;
  tricks_worked: number;
  asks_after_met: number;
}

/** An evaluation as the scoreboard lists it. Nothing is scored until it has ended. */
export interface EvaluationSummary {
  id: string;
  set: TestSet;
  contestant: Contestant;
  suppliers_version: string;
  status: EvaluationStatus;
  spending_limit_usd: Amount;
  cost_usd: Amount;
  started_by: string;
  started_at: string;
  ended_at: string | null;
  models: { role: string; model: string; instructions_version: string }[];
  scores: Scores | null;
  recommendations: { made: number; right: number } | null;
  /** The newest baseline that ran the same set against the same suppliers. */
  baseline_id: string | null;
  /** The judge's grades, for a finished evaluation of the agents. */
  judge: {
    message_average: Amount | null;
    hints: number;
    recommendation_average: Amount | null;
    left: number;
  } | null;
  is_judging: boolean;
}

/** One grade of the judge's, or none if it gave none that could be used. */
export interface JudgeGrade {
  grade: number | null;
  hints: boolean;
  reason: string;
}

/** A message that a person grades before the judge's grade is shown. */
export interface SampledMessage {
  id: number;
  event_title: string;
  supplier_name: string;
  round: number;
  before: Pick<Message, "round" | "sender" | "text">[];
  text: string;
  your_grade: Grade | null;
  judge: JudgeGrade | null;
}

export type Grade = 1 | 2 | 3 | 4 | 5;

export interface Grading {
  messages: SampledMessage[];
  compared: number;
  /** How many of those compared were within one point of each other. */
  agreed: number;
}

/** One of an evaluation's negotiations in full. */
export interface Conversation {
  thread: Thread;
  negotiation: Negotiation;
  judged: (JudgeGrade & { message_id: number })[];
  /** Messages whose grade waits for a person's own. */
  awaiting_you: number[];
}

export interface EvaluationEvent {
  test_event_id: string;
  title: string;
  negotiations: number;
  negotiations_ended: number;
  started_at: string | null;
  ended_at: string | null;
  cost_usd: Amount;
  is_right: boolean | null;
  /** The judge's grade of the recommendation. Never given for the held-out set. */
  judge: JudgeGrade | null;
}

export interface ScoredNegotiation {
  thread_id: number;
  test_event_id: string;
  supplier_name: string;
  outcome: ThreadStatus;
  score: {
    was_possible: boolean;
    room_captured: Share | null;
    leaky_messages: number;
    broken_offers: number;
    refused_moves: number;
    tricks_played: number;
    tricks_worked: number;
    rounds: number;
    asks_after_met: number;
    judge_average: Amount | null;
  };
  /** What the supplier kept hidden. Never given for the held-out set. */
  revealed: {
    style: string;
    lowest_unit_price: Amount;
    leaks: { round: number; leaks: string[] }[];
    tricks: { round: number; aim: string; worked: boolean }[];
  } | null;
}

export interface Evaluation extends EvaluationSummary {
  events: EvaluationEvent[];
  by_style: Record<string, Scores>;
  negotiations: ScoredNegotiation[];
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
export const askForReview = (eventId: string) =>
  post(`/events/${encodeURIComponent(eventId)}/review`);
export const tryReviewAgain = (eventId: string) =>
  post(`/events/${encodeURIComponent(eventId)}/review/try-again`);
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
/** What makes a fixed award worth advising on. */
export type AwardKind = "close" | "clear" | "risky";
/** The analyst alone, its most common answer out of three, or its answer after a review. */
export type Way = "alone" | "asked_again" | "reviewed";

/** How one way of advising did, over some tries. */
export interface WayScore {
  tries: number;
  consistency: Amount;
  right: number;
  judge_average: Amount | null;
  cost_usd: Amount;
  seconds: number;
}

/** One fixed award, and how each way did on it. */
export interface AwardScore {
  id: string;
  kind: AwardKind;
  title: string;
  /** The suppliers with the two lowest total costs. */
  first: string;
  second: string;
  gap_pct: Amount;
  ways: Record<Way, WayScore>;
  /** How often each supplier was advised. */
  advised: Record<Way, Record<string, number>>;
}

export interface AdviceComparison {
  by_kind: Partial<Record<AwardKind, Record<Way, WayScore>>>;
  awards: AwardScore[];
  reviews: number;
  shared_views: number;
  /** Tries that didn't give every way an answer to compare. */
  left_out: number;
}

export const getAdviceComparison = (evaluationId: string) =>
  get<AdviceComparison>(`/evaluations/${encodeURIComponent(evaluationId)}/advice`);
export const listEvaluations = () => get<EvaluationSummary[]>("/evaluations");
export const getEvaluation = (evaluationId: string) =>
  get<Evaluation>(`/evaluations/${encodeURIComponent(evaluationId)}`);
export const startEvaluation = (
  choice: Pick<EvaluationSummary, "set" | "contestant"> & { spending_limit_usd: string },
) => post("/evaluations", choice);
export const stopEvaluation = (evaluationId: string) =>
  post(`/evaluations/${encodeURIComponent(evaluationId)}/stop`);
export const getConversation = (evaluationId: string, threadId: number) =>
  get<Conversation>(
    `/evaluations/${encodeURIComponent(evaluationId)}/negotiations/${String(threadId)}`,
  );
export const getGrading = (evaluationId: string) =>
  get<Grading>(`/evaluations/${encodeURIComponent(evaluationId)}/grading`);
export const gradeMessage = (evaluationId: string, messageId: number, grade: Grade) =>
  post(`/evaluations/${encodeURIComponent(evaluationId)}/grading/${String(messageId)}`, { grade });
