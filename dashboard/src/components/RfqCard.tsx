import type { Rfq } from "../api";
import { formatCount, formatDate, formatPaymentTerms, formatSpec } from "../format";
import { Citations } from "./Citations";
import { Facts } from "./Facts";
import { Items } from "./Items";

/** What suppliers are told. */
export function RfqCard({ rfq }: { rfq: Rfq }) {
  return (
    <section className="panel" aria-labelledby="rfq">
      <h2 id="rfq">Request for quotation</h2>
      <Facts
        facts={[
          ["Product", <code key="product">{rfq.product}</code>],
          ["Quantity", formatCount(rfq.quantity)],
          ...Object.entries(rfq.specs).map(([key, value]) => formatSpec(key, value)),
          ["Certifications", <Items key="certifications" items={rfq.required_certifications} />],
          ["Deliver to", rfq.ship_to],
          ["Deliver by", formatDate(rfq.delivery_by)],
          ["Quote by", formatDate(rfq.quote_deadline)],
          ["Payment", formatPaymentTerms(rfq.payment_terms_days)],
          ["Quote in", rfq.currency],
        ]}
      />
      <Citations citations={rfq.citations} />
    </section>
  );
}
