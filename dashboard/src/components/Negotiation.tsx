import { Lock, Play, RotateCw } from "lucide-react";

import { type Move, type Negotiation, startNegotiation, type Thread, tryAgain } from "../api";
import { formatCost, formatTime } from "../format";
import { ActionButton } from "./ActionButton";
import { Facts } from "./Facts";
import { Mark } from "./Mark";
import { OfferLine } from "./OfferLine";
import { PriceTable } from "./PriceTable";

interface Props {
  thread: Thread;
  negotiation: Negotiation;
  canTryAgain: boolean;
  reload: () => Promise<void>;
}

const ENDINGS: Partial<Record<Thread["status"], string>> = {
  final_offer: "The negotiator takes the supplier's latest offer to you. Nothing is accepted yet.",
  walk_away: "The negotiator recommends walking away. The supplier hasn't been told.",
};
const DECISIONS: Record<Move["kind"], string> = {
  counteroffer: "Counteroffer",
  final_offer: "Final offer",
  walk_away: "Walk away",
};

/** How a negotiation stands: its round, its outcome, its prices and its cost. */
export function NegotiationSummary({ thread, negotiation, canTryAgain, reload }: Props) {
  const round = thread.messages.at(-1)?.round ?? 1;
  const ending = ENDINGS[thread.status];
  return (
    <>
      <p>
        Round {round} of {negotiation.last_round}
      </p>
      {ending && (
        <p>
          <strong>{ending}</strong> {negotiation.moves.at(-1)?.reason}
        </p>
      )}
      {thread.status === "needs_manager" && (
        <>
          <p className="problem">{negotiation.stop_reason}</p>
          {canTryAgain && (
            <ActionButton
              icon={RotateCw}
              label="Try again"
              act={() => tryAgain(thread.id)}
              reload={reload}
            />
          )}
        </>
      )}
      <PriceTable messages={thread.messages} />
      <Facts facts={[["Cost of model calls", formatCost(negotiation.cost_usd)]]} />
    </>
  );
}

/** Hands a supplier that has quoted to the negotiator. */
export function StartNegotiating({
  threadId,
  reload,
}: {
  threadId: number;
  reload: () => Promise<void>;
}) {
  return (
    <ActionButton
      icon={Play}
      label="Start negotiating"
      act={() => startNegotiation(threadId)}
      reload={reload}
    />
  );
}

/** What the negotiator decided and why, which the supplier never sees. */
export function Decision({ move }: { move: Move }) {
  return (
    <div className="message private">
      <p className="byline">
        <strong>{DECISIONS[move.kind]}</strong>
        <time dateTime={move.decided_at}>{formatTime(move.decided_at)}</time>
        <Mark icon={Lock} color="raspberry">
          Ours alone, never sent
        </Mark>
      </p>
      <p>{move.reason}</p>
      {move.refusal && (
        <>
          {move.offer && <OfferLine offer={move.offer} />}
          <p className="problem">Refused: {move.refusal}</p>
        </>
      )}
    </div>
  );
}
