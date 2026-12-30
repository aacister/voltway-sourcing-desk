import { Link } from "react-router";

import { listSuppliers, type Supplier } from "../api";
import { Loading } from "../components/Loading";
import { Status } from "../components/Status";
import { type Column, Table } from "../components/Table";
import { formatCount, formatCountry, formatDays, formatName, formatPaymentTerms } from "../format";
import { useLoad } from "../useLoad";

const COLUMNS: Column<Supplier>[] = [
  { heading: "Supplier", cell: (s) => <Link to={`/suppliers/${s.id}`}>{s.name}</Link> },
  { heading: "Status", cell: (s) => <Status status={s.status} /> },
  { heading: "Category", cell: (s) => formatName(s.category) },
  { heading: "Country", cell: (s) => formatCountry(s.country) },
  { heading: "Risk", numeric: true, cell: (s) => s.risk_score },
  { heading: "Quality", numeric: true, cell: (s) => s.ratings.quality.toFixed(1) },
  { heading: "Delivery", numeric: true, cell: (s) => s.ratings.delivery.toFixed(1) },
  { heading: "Defects", numeric: true, cell: (s) => `${s.defect_rate_pct}%` },
  { heading: "Lead time", numeric: true, cell: (s) => formatDays(s.lead_time_days) },
  { heading: "Payment", numeric: true, cell: (s) => formatPaymentTerms(s.payment_terms_days) },
  { heading: "Minimum order", numeric: true, cell: (s) => formatCount(s.min_order_quantity) },
];

/** Every supplier, by category. */
export function Suppliers() {
  return (
    <main>
      <h1>Suppliers</h1>
      <Loading loaded={useLoad(listSuppliers)}>
        {(suppliers) => (
          <section className="panel">
            <Table label="Suppliers" columns={COLUMNS} rows={suppliers} rowKey={(s) => s.id} />
          </section>
        )}
      </Loading>
    </main>
  );
}
