import { Link, useOutletContext } from "react-router";

import { type EventSummary, listEvents, type User } from "../api";
import { Loading } from "../components/Loading";
import { StartEvent } from "../components/StartEvent";
import { EventState } from "../components/Status";
import { type Column, Table } from "../components/Table";
import { formatCount, formatDate, formatName, formatUsd } from "../format";
import { isAgentsTurn } from "../roles";
import { useLoad } from "../useLoad";

const COLUMNS: Column<EventSummary>[] = [
  { heading: "Event", cell: (e) => <Link to={`/events/${e.id}`}>{e.title}</Link> },
  { heading: "Status", cell: (e) => <EventState status={e.status} isStopped={e.is_stopped} /> },
  { heading: "Category", cell: (e) => formatName(e.category) },
  { heading: "Product", cell: (e) => known(e.product, (code) => <code>{code}</code>) },
  { heading: "Quantity", numeric: true, cell: (e) => known(e.quantity, formatCount) },
  { heading: "Budget", numeric: true, cell: (e) => known(e.budget_usd, formatUsd) },
  { heading: "Quotes due", numeric: true, cell: (e) => known(e.quote_deadline, formatDate) },
  { heading: "Deliver by", numeric: true, cell: (e) => known(e.delivery_by, formatDate) },
  { heading: "Manager", cell: (e) => e.manager_name },
];

/** Every sourcing event, with where each stands, and a way for a manager to start another. */
export function Events() {
  const user = useOutletContext<User | undefined>();
  const { reload, ...loaded } = useLoad(listEvents, "", isAnyMoving);
  return (
    <main>
      <h1>Events</h1>
      {user?.role === "category_manager" && <StartEvent user={user} reload={reload} />}
      <Loading loaded={loaded}>
        {(events) => (
          <section className="panel">
            <Table label="Events" columns={COLUMNS} rows={events} rowKey={(e) => e.id} />
          </section>
        )}
      </Loading>
    </main>
  );
}

/** Shows a value, or a dash until the event has an RFQ. */
function known<T>(value: T | null, show: (value: T) => React.ReactNode) {
  return value === null ? "-" : show(value);
}

/** Whether an agent or a supplier is still to answer on any event. */
function isAnyMoving(events: EventSummary[]): boolean {
  return events.some(
    (event) => event.status === "negotiating" || (isAgentsTurn(event.status) && !event.is_stopped),
  );
}
