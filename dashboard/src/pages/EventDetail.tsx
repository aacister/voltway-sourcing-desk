import { Lock } from "lucide-react";
import { useParams } from "react-router";

import { getEvent, type SourcingEvent } from "../api";
import { Facts } from "../components/Facts";
import { Loading } from "../components/Loading";
import { RfqCard } from "../components/RfqCard";
import { Status } from "../components/Status";
import { formatDate, formatName, formatUsd } from "../format";
import { useLoad } from "../useLoad";

/** One sourcing event in full. */
export function EventDetail() {
  const { eventId = "" } = useParams();
  return (
    <main>
      <Loading loaded={useLoad(getEvent, eventId)}>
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

/** Voltway's own figures, which no supplier may see. */
function Limits({ event }: { event: SourcingEvent }) {
  return (
    <section className="panel" aria-labelledby="limits">
      <h2 id="limits">Limits</h2>
      <p className="status raspberry">
        <Lock aria-hidden /> Confidential. Never shared with a supplier.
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
