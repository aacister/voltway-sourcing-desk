import type { ComparedOffer, Recommendation as Recommended } from "../api";
import { formatUsd } from "../format";
import { Citations } from "./Citations";

interface Props {
  recommendation: Recommended;
  offers: ComparedOffer[];
}

/** What the analyst recommends and why, with what it costs if it isn't the cheapest. */
export function Recommendation({ recommendation, offers }: Props) {
  const { supplier_id, supplier_name, explanation, citations } = recommendation;
  const offer = offers.find((each) => each.supplier_id === supplier_id);
  return (
    <section className="panel" aria-labelledby="recommendation">
      <h2 id="recommendation">Recommendation</h2>
      <p>
        <strong>{supplier_name === null ? "No award" : `Award to ${supplier_name}`}</strong>
      </p>
      {offer && Number(offer.more_than_first) > 0 && (
        <p>
          This isn&apos;t the lowest total cost. It costs {formatUsd(offer.more_than_first)} more (
          {offer.more_than_first_pct}%).
        </p>
      )}
      <p className="text">{explanation}</p>
      <Citations citations={citations} />
    </section>
  );
}
