import { Lock } from "lucide-react";

import { Mark } from "./Mark";

/** Marks Voltway's own figures. */
export function Confidential() {
  return (
    <p>
      <Mark icon={Lock} color="raspberry">
        Confidential. Never shared with a supplier.
      </Mark>
    </p>
  );
}
