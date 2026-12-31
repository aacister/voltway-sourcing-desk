import type { Offer } from "../api";
import { formatDays, formatMoney, formatPaymentTerms } from "../format";

/** An offer on one line. */
export function OfferLine({ offer }: { offer: Offer }) {
  return (
    <p>
      <code>
        {formatMoney(offer.unit_price, offer.currency)}, {offer.incoterm},{" "}
        {formatDays(offer.lead_time_days)}, {formatPaymentTerms(offer.payment_terms_days)}
      </code>
    </p>
  );
}
