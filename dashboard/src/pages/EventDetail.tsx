import { Ban } from "lucide-react";
import { useOutletContext, useParams } from "react-router";

import { endEvent, getEvent, type SourcingEvent, type User } from "../api";
import { AgentsWork } from "../components/AgentsWork";
import { AwardForm } from "../components/AwardForm";
import { Comparison } from "../components/Comparison";
import { Confidential } from "../components/Confidential";
import { EventClock } from "../components/EventClock";
import { EventCost } from "../components/EventCost";
import { Facts } from "../components/Facts";
import { Loading } from "../components/Loading";
import { NegotiationTable } from "../components/NegotiationTable";
import { Outcome } from "../components/Outcome";
import { ReasonForm } from "../components/ReasonForm";
import { Recommendation } from "../components/Recommendation";
import { RfqApproval } from "../components/RfqApproval";
import { RfqCard } from "../components/RfqCard";
import { Shortlist } from "../components/Shortlist";
import { EventState } from "../components/Status";
import { type Amount, formatDate, formatName, formatUsd } from "../format";
import { isAgentsTurn, isDirector, manages } from "../roles";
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
              <EventState status={event.status} isStopped={needsManager(event)} />
              <span>{formatName(event.category)}</span>
              <span>{event.manager_name}</span>
              <span>Opens {formatDate(event.opens_on)}</span>
              <code>{event.id}</code>
            </p>
            {!isOver(event) && (
              <EventClock
                eventId={event.id}
                clock={event.clock}
                canChange={manages(user, event)}
                reload={reload}
              />
            )}
            <AgentsWork event={event} isManager={manages(user, event)} reload={reload} />
            <Outcome event={event} />
            {event.recommendation && (
              <Recommendation recommendation={event.recommendation} offers={event.offers} />
            )}
            {event.status === "waiting_for_award" && (
              <AwardForm
                key={`award-${event.id}`}
                event={event}
                user={user}
                mayAward={oversees(user, event)}
                reload={reload}
              />
            )}
            {event.offers.length > 0 && (
              <Comparison offers={event.offers} isNearTie={event.is_near_tie} />
            )}
            {event.threads.length > 0 && (
              <NegotiationTable
                key={event.id}
                event={event}
                isManager={manages(user, event)}
                reload={reload}
              />
            )}
            {event.shortlist.length > 0 && <Shortlist entries={event.shortlist} />}
            <Details event={event} isManager={manages(user, event)} reload={reload} />
            {event.costs.length > 0 && <EventCost costs={event.costs} />}
            {!isOver(event) && oversees(user, event) && (
              <section className="panel" aria-labelledby="end">
                <h2 id="end">End without an award</h2>
                <p className="quiet">This stops everything still running on the event.</p>
                <ReasonForm
                  key={event.id}
                  icon={Ban}
                  why="Reason for ending this event"
                  label="End event"
                  act={(reason) => endEvent(event.id, reason)}
                  reload={reload}
                />
              </section>
            )}
          </>
        )}
      </Loading>
    </main>
  );
}

/** Whether the person may award or end the event, like its manager and the director. */
function oversees(user: User | undefined, event: SourcingEvent): boolean {
  return isDirector(user) || manages(user, event);
}

/** Whether the event has its award, or ended without one. */
function isOver(event: SourcingEvent): boolean {
  return event.status === "done" || event.status === "ended";
}

/** Whether the event, or a negotiation on it, has stopped for its category manager. */
function needsManager(event: SourcingEvent): boolean {
  return event.stop_reason !== null || event.threads.some((t) => t.status === "needs_manager");
}

/** Whether an agent or a supplier is still to answer. */
function isMoving(event: SourcingEvent): boolean {
  if (isAgentsTurn(event.status)) return event.stop_reason === null;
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
          ["Target total cost per unit", usd(event.target_cost_per_unit_usd)],
          ["Walk-away total cost per unit", usd(event.walk_away_cost_per_unit_usd)],
          ["Floor unit price", usd(event.floor_unit_price_usd)],
        ]}
      />
    </section>
  );
}
