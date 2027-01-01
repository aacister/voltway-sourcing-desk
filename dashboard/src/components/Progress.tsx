import type { SourcingEvent, Thread } from "../api";
import { isUnfinished } from "../roles";

/** How far an event's negotiations have got, and what the rest are waiting for. */
export function Progress({ event }: { event: SourcingEvent }) {
  const { threads } = event;
  const finished = threads.filter((thread) => !isUnfinished(thread.status)).length;
  const at = (status: Thread["status"]) => threads.filter((thread) => thread.status === status);
  const atWork = at("negotiating");
  const stopped = at("needs_manager");
  const roundOf = (thread: Thread) => {
    const last = event.negotiations.find((found) => found.thread_id === thread.id)?.last_round;
    return `${thread.supplier_name}, round ${String(thread.messages.at(-1)?.round)} of ${String(last)}`;
  };
  return (
    <p>
      <span role="status">
        {finished} of {threads.length} negotiations finished.
      </span>
      {atWork.length > 0 && ` Negotiating with ${atWork.map(roundOf).join("; ")}.`}
      {atWork.length === 0 &&
        at("waiting_for_supplier").length > 0 &&
        " Waiting for suppliers to answer."}
      {stopped.length > 0 &&
        ` Stopped until the category manager acts: ${stopped.map((t) => t.supplier_name).join(", ")}.`}
    </p>
  );
}
