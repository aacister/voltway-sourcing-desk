import { useParams } from "react-router";

import { getSupplier, type PurchaseOrder, type Supplier, type SupplierProfile } from "../api";
import { Facts } from "../components/Facts";
import { Items } from "../components/Items";
import { Loading } from "../components/Loading";
import { Status } from "../components/Status";
import { type Column, Table } from "../components/Table";
import {
  formatCount,
  formatCountry,
  formatDate,
  formatDays,
  formatMoney,
  formatName,
  formatPaymentTerms,
  formatUsd,
} from "../format";
import { useLoad } from "../useLoad";

const ORDER_COLUMNS: Column<PurchaseOrder>[] = [
  { heading: "Order", cell: (o) => <code>{o.id}</code> },
  { heading: "Product", cell: (o) => <code>{o.product}</code> },
  { heading: "Ordered", numeric: true, cell: (o) => formatDate(o.ordered_on) },
  { heading: "Quantity", numeric: true, cell: (o) => formatCount(o.quantity) },
  { heading: "Unit price", numeric: true, cell: (o) => formatMoney(o.unit_price, o.currency) },
  { heading: "Total", numeric: true, cell: (o) => formatUsd(o.total_usd) },
  { heading: "Promised", numeric: true, cell: (o) => formatDate(o.promised_on) },
  {
    heading: "Delivered",
    numeric: true,
    cell: (o) => (o.delivered_on ? formatDate(o.delivered_on) : "Not yet"),
  },
  { heading: "Rejected", numeric: true, cell: (o) => orDash(o.units_rejected, formatCount) },
];

/** A supplier's record, and Voltway's history with it. */
export function SupplierProfilePage() {
  const { supplierId = "" } = useParams();
  return (
    <main>
      <Loading loaded={useLoad(getSupplier, supplierId)}>
        {(profile) => (
          <>
            <h1>{profile.supplier.name}</h1>
            <p className="byline">
              <Status status={profile.supplier.status} />
              <span>{formatName(profile.supplier.category)}</span>
              <span>
                {profile.supplier.city}, {formatCountry(profile.supplier.country)}
              </span>
              <span>Supplier since {profile.supplier.supplier_since}</span>
            </p>
            <div className="columns">
              <Terms supplier={profile.supplier} />
              <Risk profile={profile} />
              <Spend profile={profile} />
            </div>
            <section className="panel" aria-labelledby="orders">
              <h2 id="orders">Latest orders</h2>
              <Table
                label="Latest orders"
                columns={ORDER_COLUMNS}
                rows={profile.recent_orders}
                rowKey={(o) => o.id}
              />
            </section>
          </>
        )}
      </Loading>
    </main>
  );
}

function Terms({ supplier }: { supplier: Supplier }) {
  return (
    <section className="panel" aria-labelledby="terms">
      <h2 id="terms">Usual terms</h2>
      <Facts
        facts={[
          ["Payment", formatPaymentTerms(supplier.payment_terms_days)],
          ["Delivery terms", supplier.incoterm],
          ["Currency", supplier.currency],
          ["Lead time", formatDays(supplier.lead_time_days)],
          ["Minimum order", formatCount(supplier.min_order_quantity)],
          ["Monthly capacity", formatCount(supplier.monthly_capacity)],
          ["Contact", supplier.contact_email],
        ]}
      />
    </section>
  );
}

function Risk({ profile: { supplier, late_pct, rejected_pct } }: { profile: SupplierProfile }) {
  const percent = (value: string) => `${value}%`;
  return (
    <section className="panel" aria-labelledby="risk">
      <h2 id="risk">Risk and quality</h2>
      <Facts
        facts={[
          ["Risk score, of 100", supplier.risk_score],
          ["Quality, of 5", supplier.ratings.quality.toFixed(1)],
          ["Delivery, of 5", supplier.ratings.delivery.toFixed(1)],
          ["Communication, of 5", supplier.ratings.communication.toFixed(1)],
          ["Orders late", orDash(late_pct, percent)],
          ["Units rejected", orDash(rejected_pct, percent)],
          ["Certifications", <Items key="certifications" items={supplier.certifications} />],
        ]}
      />
    </section>
  );
}

function Spend({ profile }: { profile: SupplierProfile }) {
  return (
    <section className="panel" aria-labelledby="spend">
      <h2 id="spend">Our spend</h2>
      <Facts
        facts={[
          ...profile.spend.map(({ year, total_usd }): [string, string] => [
            String(year),
            formatUsd(total_usd),
          ]),
          ["Orders", formatCount(profile.order_count)],
        ]}
      />
    </section>
  );
}

/** Formats a value, or shows a dash when there is none yet. */
function orDash<T>(value: T | null, format: (value: T) => string): string {
  return value === null ? "-" : format(value);
}
