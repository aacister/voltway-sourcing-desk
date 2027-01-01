import type { SourcingEvent } from "../api";
import { formatTime, formatUsd } from "../format";
import { Facts } from "./Facts";

/** How the event finished: who got the order, or why nobody did. */
export function Outcome({ event: { award, ending, offers } }: { event: SourcingEvent }) {
  if (ending)
    return (
      <section className="panel" aria-labelledby="outcome">
        <h2 id="outcome">Ended without an award</h2>
        <p className="text">{ending.reason}</p>
        <p className="quiet">
          {ending.ended_by}, {formatTime(ending.ended_at)}
        </p>
      </section>
    );
  const offer = offers.find((each) => each.supplier_id === award?.supplier_id);
  if (!award || !offer) return null;
  return (
    <section className="panel" aria-labelledby="outcome">
      <h2 id="outcome">Awarded to {award.supplier_name}</h2>
      <Facts
        facts={[
          ["Price", formatUsd(offer.price)],
          ["Total cost", formatUsd(offer.total)],
          ["Approved by", award.approved_by],
          ["Approved", formatTime(award.approved_at)],
        ]}
      />
      {award.reason && <p>Against the recommendation: {award.reason}</p>}
      {award.sole_source_reason && <p>Only one supplier: {award.sole_source_reason}</p>}
    </section>
  );
}
