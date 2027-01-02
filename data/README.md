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
| `chargeable_weight_kg` | One unit's weight for freight, allowing for bulky items |
| `opens_on`, `quote_deadline`, `delivery_by` | Dates on the sim clock |
| `budget_usd` | The event's total budget, before freight and duty. Seeding raises it by the same share as the limits below. Confidential, and never given to a negotiator |
| `target_unit_price_usd`, `walk_away_unit_price_usd` | The price to aim for and the most to pay, before freight and duty. Seeding turns both into limits on total cost. Confidential |
| `floor_unit_price_usd` | The RFQ's floor: no offer may go below it |

## `evals/awards.json`

8 fixed awards for comparing ways of advising, made from stage 4's real runs on the evaluation set.

| Field | Meaning |
|---|---|
| `kind` | `close`, with the first two offers within 2%, `clear`, or `risky` when the cheapest supplier is |
| `test_event_id` | The event in `events.json` that the award is for |
| `source` | The run it comes from, and any price that was changed |
| `outcomes` | How each supplier's negotiation ended, with its last offer |

## `market/`

Weekly figures run from 2024-01-01 to 2026-12-28. For any date, use the latest row on or before it.

| File | Contents |
|---|---|
| `commodity_indexes.json` | Weekly lithium carbonate, aluminum and rubber prices |
| `fx_rates.json` | Weekly exchange rates, as units of each currency per US dollar |
| `duty_rates.json` | US duty by category and country of origin, from each effective date |
| `freight_rates.json` | Quarterly freight to the US by origin: cost per chargeable kg, and transit days |

## `spend.json`

1,500 purchase orders from 2024 to 2026, oldest first.

| Field | Meaning |
|---|---|
| `unit_price`, `currency` | What Voltway paid per unit, in the supplier's currency |
| `fx_week`, `fx_units_per_usd` | The recorded exchange rate used, from `market/fx_rates.json`; `1` for US dollars |
| `total_usd` | The order's total, without freight or duty |
| `promised_on`, `delivered_on` | Arrival dates, promised and actual |
| `units_rejected` | Units that failed inspection |

`delivered_on` and `units_rejected` are `null` for orders that had not arrived by 2026-12-28.

`SEED_NOTES.md` explains the choices behind the data.
