# Seed data notes

The choices behind the seed data, updated as each batch is added. `README.md` describes the fields. Notes on what the simulated suppliers hide are in `supplier_sim/data/README.md`, because the buyer agents must never see them.

All figures are plausible but made up. None are real market prices, exchange rates or duty rates.

## Progress

| Batch | Contents | Status |
|---|---|---|
| 1 | Suppliers and users | Done |
| 2 | Events and supplier personas | Done |
| 3 | Market data | Done |
| 4 | Purchase orders | Done |
| 5 | Policy, playbook, clause library and glossary | To do |
| 6 | Past contracts | To do |

## Suppliers and users

- Risk and quality vary, so the lowest price isn't always the best total cost. Redwater Power, for example, has a high defect rate and risk score.
- Pearl Delta Frames is blocked, to test that no one can message a blocked supplier. That leaves four usable frame suppliers.
- Suppliers quote in 8 currencies.
- Each category has one category manager. Email addresses use `.example` and can't receive mail.

## Events

- There are 12: `evt-001` to `evt-006` for evaluation, and `evt-007` to `evt-012` held out.
- Every event has at least 3 active suppliers that hold the required certifications and accept the quantity.
- Three events fall within a category manager's $50,000 limit at the walk-away price. The rest need the procurement director.
- **Open question for the stage 2 plan:** target and walk-away prices are stored on each event, but `docs/TECH_STACK.md` says the backend computes them from `tco.py`. Decide whether these are its inputs or are replaced.

## Market data

- Lithium falls 12% over the last quarter of 2026, so the negotiators have a real figure to use as leverage. Aluminum falls slightly and rubber rises, so market data doesn't always favor Voltway.
- The weekly figures stop at the end of 2026, and the events run in early 2027. Lookups use the latest row, so prices stay flat during an event.
- Duty on Chinese battery cells rises on 2026-01-01, so a lookup must respect the effective date.
- Every event leaves enough time for each qualifying supplier's lead time plus transit.

## Purchase orders

- Battery cells average about $4.1M a year, close to the $4M in `docs/SPEC.md`.
- Prices follow the market: cells track lithium, motors and frames track aluminum, tires track rubber, and cartons rise about 3% a year.
- Lateness and rejected units follow each supplier's ratings. Redwater Power is late on 78% of orders and Hanbit Energy on 38%, counting even one day.
- Orders to Pearl Delta Frames stop in June 2025, when it was blocked.
- These are routine orders, about 500 a year. They aren't linked to sourcing events.
