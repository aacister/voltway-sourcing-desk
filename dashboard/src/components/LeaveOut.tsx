import { UserX } from "lucide-react";
import { useState } from "react";

import { leaveOut } from "../api";
import { useAction } from "../useAction";
import { Field } from "./Field";
import { Problem } from "./Problem";

/** Lets the category manager finish the event without a supplier, with a reason. */
export function LeaveOut({ threadId, reload }: { threadId: number; reload: () => Promise<void> }) {
  const [reason, setReason] = useState("");
  const { run, busy, problem } = useAction(() => leaveOut(threadId, reason), reload);
  return (
    <>
      <Field label="Reason for leaving this supplier out" value={reason} onChange={setReason} />
      <Problem text={problem} />
      <div className="actions">
        <button
          type="button"
          className="minor"
          disabled={busy || reason.trim() === ""}
          onClick={run}
        >
          <UserX aria-hidden /> Leave out
        </button>
      </div>
    </>
  );
}
