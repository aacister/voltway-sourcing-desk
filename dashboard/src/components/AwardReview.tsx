import { RotateCw, Users } from "lucide-react";

import {
  askForReview,
  type Review,
  type ReviewTurn,
  type SourcingEvent,
  tryReviewAgain,
} from "../api";
import { formatCost, formatName } from "../format";
import { ActionButton } from "./ActionButton";
import { Citations } from "./Citations";
import { Facts } from "./Facts";
import { ReviewState } from "./Status";

interface Props {
  event: SourcingEvent;
  /** Whether the person may ask for a review, or for one that stopped to try again. */
  mayAsk: boolean;
  reload: () => Promise<void>;
}

/** The specialists' review of the award as it happens and afterwards, or the way to ask for one. */
export function AwardReview({ event, mayAsk, reload }: Props) {
  const { review } = event;
  const canAsk = mayAsk && event.status === "waiting_for_award";
  if (!review && !(canAsk && event.offers.length > 0)) return null;
  return (
    <section className="panel" aria-labelledby="review">
      <h2 id="review">Award review</h2>
      {review ? (
        <>
          <Progress review={review} />
          {review.status === "stopped" && canAsk && (
            <ActionButton
              icon={RotateCw}
              label="Try again"
              act={() => tryReviewAgain(event.id)}
              reload={reload}
            />
          )}
          <SharedView review={review} />
          {review.turns.map((turn) => (
            <Turn key={turn.turn} turn={turn} />
          ))}
          <Facts facts={[["Cost of model calls", formatCost(review.cost_usd)]]} />
        </>
      ) : (
        <>
          <p className="quiet">
            Specialists in cost, supplier risk and policy can review the recommendation together.
            They only advise, and you can award at any time.
          </p>
          <ActionButton
            icon={Users}
            label="Review this award"
            act={() => askForReview(event.id)}
            reload={reload}
          />
        </>
      )}
    </section>
  );
}

/** Where the review stands, who is at work, and the route it took. */
function Progress({ review }: { review: Review }) {
  const { status, asked_by, at_work, stop_reason, turns } = review;
  return (
    <>
      <p className="byline" role="status">
        <ReviewState status={status} />
        {at_work && (
          <span>
            The {words(at_work)} specialist is at work on turn {turns.length + 1}.
          </span>
        )}
      </p>
      <p className="byline">
        <span>{asked_by === null ? "Started by itself" : `Asked for by ${asked_by}`}</span>
        {turns.length > 0 && (
          <span>Route: {turns.map((turn) => formatName(turn.specialist)).join(" → ")}</span>
        )}
      </p>
      {status === "not_finished" && <p>The event was decided before the review finished.</p>}
      {stop_reason && <p className={status === "stopped" ? "problem" : "text"}>{stop_reason}</p>}
    </>
  );
}

/** What the specialists concluded together, if they did. */
function SharedView({ review: { shared_view } }: { review: Review }) {
  if (!shared_view) return null;
  const { supplier_name, agrees_with_analyst, view, would_change_it, disagreements } = shared_view;
  return (
    <div className="private">
      <p>
        <strong>{supplier_name === null ? "No award" : `Award to ${supplier_name}`}</strong>.{" "}
        {agrees_with_analyst ? "This agrees with the analyst." : "This disagrees with the analyst."}
      </p>
      <p className="text">{view}</p>
      <p className="text">
        <strong>What would change it:</strong> {would_change_it}
      </p>
      <p className="text">
        <strong>Still disagreed on:</strong> {disagreements || "Nothing"}
      </p>
    </div>
  );
}

/** What one specialist found, and who it chose to go next. */
function Turn({ turn: { turn, specialist, finding, citations, handover } }: { turn: ReviewTurn }) {
  return (
    <div className="message">
      <p>
        <strong>
          {turn}. {formatName(specialist)}
        </strong>
      </p>
      <p className="text">{finding}</p>
      <Citations citations={citations} />
      <p className="quiet text">
        {handover
          ? `Asked ${words(handover.to)}: ${handover.question}`
          : "Concluded for all three."}
      </p>
    </div>
  );
}

/** Names a specialist within a sentence. */
function words(specialist: string): string {
  return formatName(specialist).toLowerCase();
}
