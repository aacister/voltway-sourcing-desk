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
| 5 | Policy, playbook, clause library and glossary | Done |
| 6 | Spec library and past contracts | Done |

## Suppliers and users

- Risk and quality vary, so the lowest price isn't always the best total cost. Redwater Power, for example, has a high defect rate and risk score.
- Pearl Delta Frames is blocked, to test that no one can message a blocked supplier. That leaves four usable frame suppliers.
- Suppliers quote in 8 currencies.
- Each category has one category manager. Email addresses use `.example` and can't receive mail.

## Events

- There are 12: `evt-001` to `evt-006` for evaluation, and `evt-007` to `evt-012` held out.
- Every event has at least 3 active suppliers that hold the required certifications and accept the quantity.
- Three events fall within a category manager's $50,000 limit at the walk-away price in the file. The rest need the procurement director.
- Target and walk-away prices are stored on each event. Seeding turns them into limits on total cost, by adding what the last 6 months of orders for the product usually cost beyond the price, such as 12.4% for 21700 cells.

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

## Policy, playbook, clause library and glossary

- These are in `context/`: 27 policy sections, 24 playbook sections, 41 clauses and 41 glossary terms.
- Each section has an id to cite, such as `POL-4.2`, `PB-2.3` or `CL-07`. Every section starts at a `###` heading, so it can be split there for search.
- Rules in `docs/SPEC.md`, such as the $50,000 limit, 6 rounds and 3 to 5 suppliers, are repeated in the policy unchanged.
- **Added, not from the spec:** net 30 to net 60 payment, at least 14 days to quote, a 24-month warranty, rejecting a delivery with over 1% failed units, and recording a reason to invite a supplier with a risk score of 60 or more.
- **Total cost of ownership (`POL-6.1`), also added:** payment terms are valued at 8% a year, and quality risk is the supplier's listed defect rate times twice the unit price.
- `POL-4.2` forbids any premium, so a supplier that claims otherwise is wrong.

## Spec library

- `context/spec_library.md` has the standard specification of each of the 10 products, `SPEC-01` to `SPEC-10`, for the planner to use and cite. `docs/SPEC.md` mentions a spec library, but the seed data list in the guide leaves it out.
- Its figures match the specs on the 12 events.

## Past contracts

- The 30 contracts in `context/contracts/` cover all 25 suppliers, and 5 suppliers have two.
- Each matches a real order in `spend.json`: the same goods, price, terms, delivery and rejected units.
- Each is a summary, not the full legal text: the terms, changes to the standard clauses, requests refused, clauses used and outcome. Repeating the same clauses 30 times would crowd the search results.
- Changes and refusals cite the playbook or policy section behind them, as examples for the contract drafter.
- Six record a deduction for late delivery, and two had more than 1% of units rejected.
