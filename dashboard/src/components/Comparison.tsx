import type { ComparedOffer } from "../api";
import {
  formatCount,
  formatCountry,
  formatDate,
  formatDays,
  formatRate,
  formatUsd,
} from "../format";
import { type Column, Table } from "./Table";

const TOTALS: Column<ComparedOffer>[] = [
  { heading: "Rank", numeric: true, cell: (o) => o.rank },
  { heading: "Supplier", cell: (o) => o.supplier_name },
  { heading: "Price", numeric: true, cell: (o) => formatUsd(o.price) },
  { heading: "Freight", numeric: true, cell: (o) => formatUsd(o.freight) },
  { heading: "Duty", numeric: true, cell: (o) => formatUsd(o.duty) },
  { heading: "Quality risk", numeric: true, cell: (o) => formatUsd(o.quality_risk) },
  { heading: "Payment credit", numeric: true, cell: (o) => `-${formatUsd(o.payment_credit)}` },
  { heading: "Total cost", numeric: true, cell: (o) => <strong>{formatUsd(o.total)}</strong> },
  { heading: "Per unit", numeric: true, cell: (o) => formatRate(o.per_unit) },
  {
    heading: "More than first",
    numeric: true,
    cell: (o) =>
      o.rank === 1 ? "-" : `${formatUsd(o.more_than_first)}, ${o.more_than_first_pct}%`,
  },
];
const RATES: Column<ComparedOffer>[] = [
  { heading: "Supplier", cell: (o) => o.supplier_name },
  {
    heading: "Unit price and quantity",
    numeric: true,
    cell: ({ offer }) => `${formatRate(offer.unit_price)} x ${formatCount(offer.quantity)}`,
  },
  { heading: "From", cell: (o) => `${formatCountry(o.country)}, ${o.offer.incoterm}` },
  { heading: "Weight each", numeric: true, cell: (o) => `${o.chargeable_weight_kg} kg` },
  {
    heading: "Freight a kg",
    numeric: true,
    cell: (o) => `${formatRate(o.freight_usd_per_kg)}, ${formatDate(o.freight_effective_from)}`,
  },
  {
    heading: "Duty rate",
    numeric: true,
    cell: (o) => `${o.duty_rate_pct}%, ${formatDate(o.duty_effective_from)}`,
  },
  { heading: "Defect rate", numeric: true, cell: (o) => `${o.defect_rate_pct}%` },
  {
    heading: "Payment after",
    numeric: true,
    cell: (o) => formatDays(o.offer.payment_terms_days),
  },
];

/** Each final offer's total cost, in order, with enough to check the sums by hand. */
export function Comparison({ offers, isNearTie }: { offers: ComparedOffer[]; isNearTie: boolean }) {
  return (
    <section className="panel" aria-labelledby="comparison">
      <h2 id="comparison">Comparison</h2>
      {isNearTie && <p>The first two offers are within 1% on total cost (POL-6.2).</p>}
      <Table label="Total cost" columns={TOTALS} rows={offers} rowKey={(o) => o.supplier_id} />
      <h3>What it is worked out from</h3>
      <Table label="Rates" columns={RATES} rows={offers} rowKey={(o) => o.supplier_id} />
      <p className="quiet">
        Each rate has the date it took effect. We pay freight only under FCA and FOB, and duty under
        all terms. Quality risk is the defect rate on twice the price. The payment credit is 8% a
        year on the price (POL-6.1).
      </p>
    </section>
  );
}
