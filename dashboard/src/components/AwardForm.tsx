import { Handshake } from "lucide-react";
import { useState } from "react";

import { approveAward, type SourcingEvent, type User } from "../api";
import { formatUsd } from "../format";
import { isDirector } from "../roles";
import { useAction } from "../useAction";
import { Field } from "./Field";
import { Problem } from "./Problem";

interface Props {
  event: SourcingEvent;
  user: User | undefined;
  /** Whether the person may award this event, if the price is within their limit. */
  mayAward: boolean;
  reload: () => Promise<void>;
}

/** Lets the category manager or the director choose who gets the order, and says who must. */
export function AwardForm({ event, user, mayAward, reload }: Props) {
  const { offers, recommendation } = event;
  const [supplierId, setSupplierId] = useState(recommendation?.supplier_id ?? "");
  const [reason, setReason] = useState("");
  const [soleReason, setSoleReason] = useState("");
  const isAgainst = supplierId !== recommendation?.supplier_id;
  const offer = offers.find((each) => each.supplier_id === supplierId);
  const needsDirector = offer?.needs_director && !isDirector(user);
  const { run, busy, problem } = useAction(
    () =>
      approveAward(event.id, {
        supplier_id: supplierId,
        reason: isAgainst ? reason : null,
        sole_source_reason: event.is_sole_source ? soleReason : null,
      }),
    reload,
  );
  const isExplained =
    (!isAgainst || reason.trim() !== "") && (!event.is_sole_source || soleReason.trim() !== "");
  return (
    <section className="panel" aria-labelledby="award">
      <h2 id="award">Award</h2>
      {offers.length === 0 && (
        <p>There is no final offer to award, so the event can only be ended without one.</p>
      )}
      {offer && (
        <p>
          {offer.supplier_name}&apos;s price is {formatUsd(offer.price)}.{" "}
          {offer.needs_director
            ? "That is over the category manager's limit, so the procurement director must approve it (POL-1.3)."
            : "The category manager or the procurement director can approve it (POL-1.3)."}
        </p>
      )}
      {mayAward && offers.length > 0 && (
        <>
          <label>
            Supplier
            <select
              value={supplierId}
              onChange={(change) => {
                setSupplierId(change.target.value);
              }}
            >
              {offers.map((each) => (
                <option key={each.supplier_id} value={each.supplier_id}>
                  {each.supplier_name}, {formatUsd(each.total)}
                </option>
              ))}
            </select>
          </label>
          {!needsDirector && (
            <>
              {isAgainst && (
                <Field
                  label="Reason for not following the recommendation"
                  value={reason}
                  onChange={setReason}
                />
              )}
              {event.is_sole_source && (
                <Field
                  label="Reason for awarding after negotiating with only one supplier"
                  value={soleReason}
                  onChange={setSoleReason}
                />
              )}
              <Problem text={problem} />
              <div className="actions">
                <button type="button" disabled={busy || !isExplained} onClick={run}>
                  <Handshake aria-hidden /> Approve award
                </button>
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}
