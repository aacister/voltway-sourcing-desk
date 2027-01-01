/** The RFQ and prices as the category manager edits them: text until they are approved. */
import type { Prices, Rfq, SourcingEvent, Terms } from "./api";
import type { Amount } from "./format";

export interface Fields {
  specs: Record<string, string>;
  quantity: string;
  certifications: string;
  shipTo: string;
  deliveryBy: string;
  quoteDeadline: string;
  paymentDays: string;
  budget: string;
  target: string;
  walkAway: string;
  floor: string;
}

/** Returns an event's RFQ and prices, ready to edit. Prices are blank if none were suggested. */
export function fieldsOf(event: SourcingEvent, rfq: Rfq): Fields {
  return {
    specs: Object.fromEntries(Object.entries(rfq.specs).map(([k, v]) => [k, String(v)])),
    quantity: String(rfq.quantity),
    certifications: rfq.required_certifications.join(", "),
    shipTo: rfq.ship_to,
    deliveryBy: rfq.delivery_by,
    quoteDeadline: rfq.quote_deadline,
    paymentDays: String(rfq.payment_terms_days),
    budget: event.budget_usd ?? "",
    target: event.target_cost_per_unit_usd ?? "",
    walkAway: event.walk_away_cost_per_unit_usd ?? "",
    floor: event.floor_unit_price_usd ?? "",
  };
}

/** Changes some fields. A budget of walk-away cost times quantity, as suggested, stays so. */
export function changeFields(fields: Fields, changed: Partial<Fields>): Fields {
  const edited = { ...fields, ...changed };
  const isSuggested = Math.round(Number(fields.budget) * 100) === suggestedCents(fields);
  if (!isSuggested || changed.budget !== undefined) return edited;
  return { ...edited, budget: (suggestedCents(edited) / 100).toFixed(2) };
}

/** Returns the budget to suggest, in whole cents so that the sum is exact. */
function suggestedCents({ walkAway, quantity }: Fields): number {
  return Math.round(Number(walkAway) * 100) * Number(quantity);
}

/** Returns what the RFQ asks for, or nothing while a field is blank or not a whole number. */
export function readTerms(fields: Fields, rfq: Rfq): Terms | undefined {
  const quantity = Number(fields.quantity);
  const paymentDays = Number(fields.paymentDays);
  const filled = [fields.quantity, fields.paymentDays, fields.deliveryBy, fields.quoteDeadline];
  if (filled.includes("") || !Number.isInteger(quantity) || !Number.isInteger(paymentDays)) return;
  return {
    specs: Object.fromEntries(
      Object.entries(rfq.specs).map(([name, was]) => [name, like(was, fields.specs[name] ?? "")]),
    ),
    quantity,
    required_certifications: fields.certifications
      .split(",")
      .map((name) => name.trim())
      .filter(Boolean),
    ship_to: fields.shipTo,
    delivery_by: fields.deliveryBy,
    quote_deadline: fields.quoteDeadline,
    payment_terms_days: paymentDays,
  };
}

/** Returns the terms that decide which suppliers qualify, as a query. */
export function whatDecides(terms: Terms): string {
  const asked = new URLSearchParams({
    quantity: String(terms.quantity),
    delivery_by: terms.delivery_by,
    quote_deadline: terms.quote_deadline,
  });
  for (const name of terms.required_certifications) asked.append("required_certifications", name);
  return asked.toString();
}

/** Returns the prices, or nothing while one is blank. */
export function readPrices(fields: Fields): Prices | undefined {
  const { budget, target, walkAway, floor } = fields;
  if ([budget, target, walkAway, floor].includes("")) return;
  return {
    budget_usd: budget as Amount,
    target_cost_per_unit_usd: target as Amount,
    walk_away_cost_per_unit_usd: walkAway as Amount,
    floor_unit_price_usd: floor as Amount,
  };
}

/** Returns an edited specification as the kind of value it was. */
function like(was: string | number | boolean, text: string): string | number | boolean {
  if (typeof was === "boolean") return text === "true";
  return typeof was === "number" && text !== "" ? Number(text) : text;
}
