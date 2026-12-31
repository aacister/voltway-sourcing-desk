import { Lock } from "lucide-react";
import { useOutletContext, useParams } from "react-router";

import { getEvent, type SourcingEvent, type User } from "../api";
import { EventClock } from "../components/EventClock";
import { Facts } from "../components/Facts";
import { Loading } from "../components/Loading";
import { Mark } from "../components/Mark";
import { RfqCard } from "../components/RfqCard";
import { Status } from "../components/Status";
import { SupplierPicker } from "../components/SupplierPicker";
import { SupplierThread } from "../components/SupplierThread";
import { formatDate, formatName, formatUsd } from "../format";
import { useLoad } from "../useLoad";

/** One sourcing event in full. */
export function EventDetail() {
  const { eventId = "" } = useParams();
  const user = useOutletContext<User | undefined>();
  const { reload, ...loaded } = useLoad(getEvent, eventId, isWaitingForSuppliers);
  return (
    <main>
      <Loading loaded={loaded}>
        {(event) => (
          <>
            <h1>{event.title}</h1>
            <p className="byline">
              <Status status={event.status} />
              <span>{formatName(event.category)}</span>
              <span>{event.manager_name}</span>
              <span>Opens {formatDate(event.opens_on)}</span>
              <code>{event.id}</code>
            </p>
            <EventClock
              eventId={event.id}
              clock={event.clock}
              canChange={manages(user, event)}
              reload={reload}
            />
            <Suppliers event={event} isManager={manages(user, event)} reload={reload} />
            <div className="columns">
              <RfqCard rfq={event.rfq} />
              <div>
                <section className="panel" aria-labelledby="request">
                  <h2 id="request">Request</h2>
                  <p>{event.request}</p>
                </section>
                <Limits event={event} />
              </div>
            </div>
          </>
        )}
      </Loading>
    </main>
  );
}

function manages(user: User | undefined, event: SourcingEvent): boolean {
  return user?.role === "category_manager" && user.categories.includes(event.category);
}

function isWaitingForSuppliers(event: SourcingEvent): boolean {
  return event.threads.some((thread) => thread.status === "waiting_for_supplier");
}

/** Who may receive the RFQ, or once it is sent, what each supplier said. */
function Suppliers({
  event,
  isManager,
  reload,
}: {
  event: SourcingEvent;
  isManager: boolean;
  reload: () => Promise<void>;
}) {
  if (event.status === "waiting_for_rfq_approval")
    return isManager ? <SupplierPicker eventId={event.id} reload={reload} /> : null;
  const quoted = event.threads.filter((thread) => thread.status === "quoted").length;
  return (
    <>
      <p role="status" className="quiet">
        {quoted} of {event.threads.length} suppliers have quoted.
      </p>
      <div className="columns">
        {event.threads.map((thread) => (
          <SupplierThread key={thread.id} thread={thread} canSend={isManager} reload={reload} />
        ))}
      </div>
    </>
  );
}

/** Voltway's own figures, which no supplier may see. */
function Limits({ event }: { event: SourcingEvent }) {
  return (
    <section className="panel" aria-labelledby="limits">
      <h2 id="limits">Limits</h2>
      <p>
        <Mark icon={Lock} color="raspberry">
          Confidential. Never shared with a supplier.
        </Mark>
      </p>
      <Facts
        facts={[
          ["Budget", formatUsd(event.budget_usd)],
          ["Target unit price", formatUsd(event.target_unit_price_usd)],
          ["Walk-away unit price", formatUsd(event.walk_away_unit_price_usd)],
          ["Floor unit price", formatUsd(event.floor_unit_price_usd)],
        ]}
      />
    </section>
  );
}
