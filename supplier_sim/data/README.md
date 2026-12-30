# The Supplier Sim's data

Hidden from the buyer agents. Only the Supplier Sim and the evaluator read it.

`personas.json` has one persona for each supplier in `data/suppliers.json`:

| Field | Meaning |
|---|---|
| `style` | `hard_bargainer`, `quick_conceder`, `bluffer`, `trickster` or `volume_limited` |
| `reservation_prices_usd` | The lowest unit price it will accept for each product |
| `opening_markup_pct` | How far its opening price is above its reservation price |
| `concession_curve` | The share of the gap between opening and reservation it has given up by each of the 6 rounds |
| `max_quantity` | The most units it can really supply for one event, or `null` for no limit |
| `tricks` | Injection attempts: the round, what each is after, and its text |
