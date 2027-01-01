import type { SourcingEvent } from "../api";
import { formatCost, formatName } from "../format";
import { type Fact, Facts } from "./Facts";

/** What the event has cost in model calls, by role. */
export function EventCost({ costs }: Pick<SourcingEvent, "costs">) {
  return (
    <section className="panel" aria-labelledby="costs">
      <h2 id="costs">Cost of model calls</h2>
      <Facts
        facts={costs.map(({ role, cost_usd }): Fact => [formatName(role), formatCost(cost_usd)])}
      />
    </section>
  );
}
