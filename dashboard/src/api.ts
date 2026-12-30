/** The backend's operations, one function for each. */
import { get } from "./connection";
import type { Amount } from "./format";

export type EventStatus = "waiting_for_rfq_approval" | "negotiating";
export type SupplierStatus = "active" | "blocked";

export interface User {
  id: string;
  name: string;
  role: string;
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

export interface SourcingEvent {
  id: string;
  title: string;
  category: string;
  status: EventStatus;
  manager_name: string;
  request: string;
  opens_on: string;
  budget_usd: Amount;
  target_unit_price_usd: Amount;
  walk_away_unit_price_usd: Amount;
  floor_unit_price_usd: Amount;
  rfq: Rfq;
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
export const listSuppliers = () => get<Supplier[]>("/suppliers");
export const getSupplier = (supplierId: string) =>
  get<SupplierProfile>(`/suppliers/${encodeURIComponent(supplierId)}`);
