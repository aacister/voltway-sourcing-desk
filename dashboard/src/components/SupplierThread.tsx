import { CircleAlert, RotateCw, UserX } from "lucide-react";
import { Fragment, type ReactNode } from "react";

import {
  leaveOut,
  type Message,
  type Negotiation,
  type Offer,
  resendMessage,
  type Thread,
} from "../api";
import { formatCount, formatDays, formatMoney, formatPaymentTerms, formatTime } from "../format";
import { latestOffer } from "../offers";
import { isUnfinished } from "../roles";
import { ActionButton } from "./ActionButton";
import { Facts } from "./Facts";
import { Mark } from "./Mark";
import { Decision, NegotiationSummary } from "./Negotiation";
import { OfferLine } from "./OfferLine";
import { ReasonForm } from "./ReasonForm";
import { ThreadState } from "./Status";

interface Props {
  thread: Thread;
  negotiation: Negotiation | undefined;
  isManager: boolean;
  reload: () => Promise<void>;
  /** What else the page knows of it, shown first. */
  children?: ReactNode;
}

/** One supplier: where it stands, its latest offer, and the conversation. */
export function SupplierThread({ thread, negotiation, isManager, reload, children }: Props) {
  const heading = `thread-${String(thread.id)}`;
  const quote = latestOffer(thread, "supplier");
  const asked = thread.messages.findLast((message) => message.sender === "voltway");
  return (
    <section className="panel wide" aria-labelledby={heading}>
      <h2 id={heading}>{thread.supplier_name}</h2>
      <div role="status">
        <ThreadState status={thread.status} />
      </div>
      {children}
      <div className="columns">
        <div>
          {quote && negotiation && (
            <NegotiationSummary
              thread={thread}
              negotiation={negotiation}
              canTryAgain={isManager}
              reload={reload}
            />
          )}
          {quote && <p className="quiet">The supplier's latest offer</p>}
          {quote && <Quote offer={quote} />}
          {thread.risk_reason && (
            <p className="quiet">Invited despite its risk score: {thread.risk_reason}</p>
          )}
          {thread.left_out_reason && <p>Left out: {thread.left_out_reason}</p>}
          {thread.left_out_at && (
            <p className="quiet">
              {thread.left_out_by && `${thread.left_out_by}, `}
              {formatTime(thread.left_out_at)}
            </p>
          )}
          {isManager && isUnfinished(thread.status) && (
            <ReasonForm
              icon={UserX}
              why="Reason for leaving this supplier out"
              label="Leave out"
              act={(reason) => leaveOut(thread.id, reason)}
              reload={reload}
            />
          )}
        </div>
        <div>
          <Conversation thread={thread} negotiation={negotiation} />
          {isManager && asked && !asked.delivered && thread.status !== "left_out" && (
            <ActionButton
              icon={RotateCw}
              label="Send again"
              act={() => resendMessage(asked.id)}
              reload={reload}
            />
          )}
        </div>
      </div>
    </section>
  );
}

/** Every message, each answer followed by what the negotiator decided about it. */
function Conversation({
  thread,
  negotiation,
}: {
  thread: Thread;
  negotiation: Negotiation | undefined;
}) {
  return thread.messages.map((message) => (
    <Fragment key={message.id}>
      <Said message={message} supplierName={thread.supplier_name} />
      {message.sender === "supplier" &&
        negotiation?.moves
          .filter((move) => move.round === message.round)
          .map((move) => <Decision key={move.id} move={move} />)}
    </Fragment>
  ));
}

function Quote({ offer }: { offer: Offer }) {
  return (
    <Facts
      facts={[
        ["Unit price", formatMoney(offer.unit_price, offer.currency)],
        ["Quantity", formatCount(offer.quantity)],
        ["Delivery terms", offer.incoterm],
        ["Lead time", formatDays(offer.lead_time_days)],
        ["Payment", formatPaymentTerms(offer.payment_terms_days)],
      ]}
    />
  );
}

function Said({ message, supplierName }: { message: Message; supplierName: string }) {
  return (
    <div className="message">
      <p className="byline">
        <strong>{message.sender === "voltway" ? "Voltway" : supplierName}</strong>
        <time dateTime={message.sent_at}>{formatTime(message.sent_at)}</time>
        {!message.delivered && (
          <Mark icon={CircleAlert} color="marigold">
            Not delivered yet
          </Mark>
        )}
      </p>
      <p className="text">{message.text}</p>
      {message.offer && <OfferLine offer={message.offer} />}
    </div>
  );
}
