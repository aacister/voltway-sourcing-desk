import { Link } from "react-router";

import { type EventSummary, listEvents } from "../api";
import { Loading } from "../components/Loading";
import { Status } from "../components/Status";
import { type Column, Table } from "../components/Table";
import { formatCount, formatDate, formatName, formatUsd } from "../format";
import { useLoad } from "../useLoad";

const COLUMNS: Column<EventSummary>[] = [
  { heading: "Event", cell: (e) => <Link to={`/events/${e.id}`}>{e.title}</Link> },
  { heading: "Status", cell: (e) => <Status status={e.status} /> },
  { heading: "Category", cell: (e) => formatName(e.category) },
  { heading: "Product", cell: (e) => <code>{e.product}</code> },
  { heading: "Quantity", numeric: true, cell: (e) => formatCount(e.quantity) },
  { heading: "Budget", numeric: true, cell: (e) => formatUsd(e.budget_usd) },
  { heading: "Quotes due", numeric: true, cell: (e) => formatDate(e.quote_deadline) },
  { heading: "Deliver by", numeric: true, cell: (e) => formatDate(e.delivery_by) },
  { heading: "Manager", cell: (e) => e.manager_name },
];

/** Every sourcing event, with where each stands. */
export function Events() {
  return (
    <main>
      <h1>Events</h1>
      <Loading loaded={useLoad(listEvents)}>
        {(events) => (
          <section className="panel">
            <Table label="Events" columns={COLUMNS} rows={events} rowKey={(e) => e.id} />
          </section>
        )}
      </Loading>
    </main>
  );
}
