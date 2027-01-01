import { useOutletContext, useParams } from "react-router";

import { getEvent, type SourcingEvent, type User } from "../api";
import { Confidential } from "../components/Confidential";
import { EventClock } from "../components/EventClock";
import { Facts } from "../components/Facts";
import { Loading } from "../components/Loading";
import { Planning } from "../components/Planning";
import { RfqApproval } from "../components/RfqApproval";
import { RfqCard } from "../components/RfqCard";
import { EventState } from "../components/Status";
import { SupplierThread } from "../components/SupplierThread";
import { type Amount, formatDate, formatName, formatUsd } from "../format";
import { useLoad } from "../useLoad";

/** One sourcing event in full. */
export function EventDetail() {
  const { eventId = "" } = useParams();
  const user = useOutletContext<User | undefined>();
  const { reload, ...loaded } = useLoad(getEvent, eventId, isMoving);
  return (
    <main>
      <Loading loaded={loaded}>
        {(event) => (
          <>
            <h1>{event.title}</h1>
            <p className="byline">
              <EventState status={event.status} isStopped={event.stop_reason !== null} />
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
            <Planning event={event} isManager={manages(user, event)} reload={reload} />
            <Suppliers event={event} isManager={manages(user, event)} reload={reload} />
            <Details event={event} isManager={manages(user, event)} reload={reload} />
          </>
        )}
      </Loading>
    </main>
  );
}

function manages(user: User | undefined, event: SourcingEvent): boolean {
  return user?.role === "category_manager" && user.categories.includes(event.category);
}

/** Whether an agent or a supplier is still to answer. */
function isMoving(event: SourcingEvent): boolean {
  if (event.status === "planning") return event.stop_reason === null;
  return event.threads.some(
    ({ status }) => status === "waiting_for_supplier" || status === "negotiating",
  );
}

interface PartProps {
  event: SourcingEvent;
  isManager: boolean;
  reload: () => Promise<void>;
}

/** What is being bought, which the category manager can change until it is approved. */
function Details({ event, isManager, reload }: PartProps) {
  const { rfq } = event;
  if (rfq && isManager && event.status === "waiting_for_rfq_approval")
    return (
      <RfqApproval key={event.id} event={event} rfq={rfq} reload={reload}>
        <Request event={event} />
      </RfqApproval>
    );
  return (
    <div className="columns">
      {rfq && <RfqCard rfq={rfq} />}
      <div>
        <Request event={event} />
        {rfq && <Limits event={event} />}
      </div>
    </div>
  );
}

/** What the category manager asked for, with any questions they have answered. */
function Request({ event }: { event: SourcingEvent }) {
  return (
    <section className="panel" aria-labelledby="request">
      <h2 id="request">Request</h2>
      <p className="text">{event.request}</p>
      {event.questions.map(
        ({ id, question, answer }) =>
          answer !== null && (
            <div key={id} className="private">
              <p className="quiet text">{question}</p>
              <p className="text">{answer}</p>
            </div>
          ),
      )}
    </section>
  );
}

/** What each supplier said, once the RFQ is sent. */
function Suppliers({ event, isManager, reload }: PartProps) {
  if (event.threads.length === 0) return null;
  const quoted = event.threads.filter((thread) =>
    thread.messages.some((message) => message.sender === "supplier"),
  ).length;
  return (
    <>
      <p role="status" className="quiet">
        {quoted} of {event.threads.length} suppliers have quoted.
      </p>
      <div className="columns">
        {event.threads.map((thread) => (
          <SupplierThread
            key={thread.id}
            thread={thread}
            negotiation={event.negotiations.find((found) => found.thread_id === thread.id)}
            isManager={isManager}
            reload={reload}
          />
        ))}
      </div>
    </>
  );
}

/** Shows a price, or that the category manager is still to set it. */
function usd(amount: Amount | null): string {
  return amount === null ? "Not set" : formatUsd(amount);
}

/** Voltway's own figures, which no supplier may see. */
function Limits({ event }: { event: SourcingEvent }) {
  return (
    <section className="panel" aria-labelledby="limits">
      <h2 id="limits">Limits</h2>
      <Confidential />
      <Facts
        facts={[
          ["Budget", usd(event.budget_usd)],
          ["Target unit price", usd(event.target_unit_price_usd)],
          ["Walk-away unit price", usd(event.walk_away_unit_price_usd)],
          ["Floor unit price", usd(event.floor_unit_price_usd)],
        ]}
      />
    </section>
  );
}
