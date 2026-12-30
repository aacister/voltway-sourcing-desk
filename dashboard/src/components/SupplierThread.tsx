import { CircleAlert, RotateCw } from "lucide-react";

import { type Message, type Offer, resendMessage, type Thread } from "../api";
import { formatCount, formatDays, formatMoney, formatPaymentTerms, formatTime } from "../format";
import { useAction } from "../useAction";
import { Facts } from "./Facts";
import { Mark } from "./Mark";
import { Problem } from "./Problem";
import { Status } from "./Status";

interface Props {
  thread: Thread;
  canSend: boolean;
  reload: () => Promise<void>;
}

/** The conversation with one supplier, with its quote first. */
export function SupplierThread({ thread, canSend, reload }: Props) {
  const heading = `thread-${String(thread.id)}`;
  const quote = thread.messages.findLast((message) => message.offer)?.offer;
  const asked = thread.messages.findLast((message) => message.sender === "voltway");
  return (
    <section className="panel" aria-labelledby={heading}>
      <h2 id={heading}>{thread.supplier_name}</h2>
      <Status status={thread.status} />
      {quote && <Quote offer={quote} />}
      {thread.risk_reason && (
        <p className="quiet">Invited despite its risk score: {thread.risk_reason}</p>
      )}
      {thread.messages.map((message) => (
        <Said key={message.id} message={message} supplierName={thread.supplier_name} />
      ))}
      {canSend && asked && thread.status === "waiting_for_supplier" && (
        <SendAgain messageId={asked.id} reload={reload} />
      )}
    </section>
  );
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
      <p>{message.text}</p>
    </div>
  );
}

function SendAgain({ messageId, reload }: { messageId: number; reload: () => Promise<void> }) {
  const { run, busy, problem } = useAction(() => resendMessage(messageId), reload);
  return (
    <>
      <Problem text={problem} />
      <div className="actions">
        <button type="button" disabled={busy} onClick={run}>
          <RotateCw aria-hidden /> Send again
        </button>
      </div>
    </>
  );
}
