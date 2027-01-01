import type { LucideIcon } from "lucide-react";
import { useState } from "react";

import { useAction } from "../useAction";
import { Field } from "./Field";
import { Problem } from "./Problem";

interface Props {
  icon: LucideIcon;
  /** The label of the box for the reason. */
  why: string;
  label: string;
  act: (reason: string) => Promise<void>;
  reload: () => Promise<void>;
}

/** A button for something that needs a reason. */
export function ReasonForm({ icon: Icon, why, label, act, reload }: Props) {
  const [reason, setReason] = useState("");
  const { run, busy, problem } = useAction(() => act(reason), reload);
  return (
    <>
      <Field label={why} value={reason} onChange={setReason} />
      <Problem text={problem} />
      <div className="actions">
        <button
          type="button"
          className="minor"
          disabled={busy || reason.trim() === ""}
          onClick={run}
        >
          <Icon aria-hidden /> {label}
        </button>
      </div>
    </>
  );
}
