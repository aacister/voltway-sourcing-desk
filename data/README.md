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
