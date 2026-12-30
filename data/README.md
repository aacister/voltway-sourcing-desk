# Voltway's business data

All companies and people are fictional. Money is a string with a currency code beside it or in its name, never a float.

## `suppliers.json`

25 suppliers, 5 in each category: `battery_cells`, `motors`, `frames`, `tires` and `packaging`.

| Field | Meaning |
|---|---|
| `currency`, `incoterm` | How the supplier normally quotes |
| `monthly_capacity`, `min_order_quantity` | In units: cells, motors, frames, tires or cartons |
| `lead_time_days`, `payment_terms_days` | The supplier's standard terms |
| `ratings` | Quality, delivery and communication, from 1 (poor) to 5 (excellent) |
| `defect_rate_pct` | Percentage of units rejected on arrival |
| `risk_score` | From 0 (lowest risk) to 100 (highest), set by the supplier risk team |
| `status` | `active`, or `blocked` when no one may message the supplier |

## `users.json`

3 category managers and the procurement director. `approval_limit_usd` is the largest award each may approve; `null` means no limit.

## `events.json` and `evals/held_out/events.json`

12 sourcing events in the same form: 6 for evaluation, and 6 held out, which are opened only to score changes.

| Field | Meaning |
|---|---|
| `request` | What the category manager asked for, in their words |
| `product`, `specs`, `quantity`, `required_certifications` | What to buy |
| `opens_on`, `quote_deadline`, `delivery_by` | Dates on the sim clock |
| `budget_usd` | The event's total budget. Confidential, and never given to a negotiator |
| `target_unit_price_usd`, `walk_away_unit_price_usd` | The price to aim for and the most to pay. Confidential |
| `floor_unit_price_usd` | The RFQ's floor: no offer may go below it |
