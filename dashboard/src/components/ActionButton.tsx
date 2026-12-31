import type { LucideIcon } from "lucide-react";

import { useAction } from "../useAction";
import { Problem } from "./Problem";

interface Props {
  icon: LucideIcon;
  label: string;
  act: () => Promise<void>;
  reload: () => Promise<void>;
}

/** A button that asks the backend to do something, and says so if it can't. */
export function ActionButton({ icon: Icon, label, act, reload }: Props) {
  const { run, busy, problem } = useAction(act, reload);
  return (
    <>
      <Problem text={problem} />
      <div className="actions">
        <button type="button" disabled={busy} onClick={run}>
          <Icon aria-hidden /> {label}
        </button>
      </div>
    </>
  );
}
