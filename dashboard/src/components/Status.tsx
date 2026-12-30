import { Ban, CircleCheck, Hourglass, type LucideIcon } from "lucide-react";

import type { EventStatus, SupplierStatus } from "../api";

const LOOKS: Record<EventStatus | SupplierStatus, [LucideIcon, string, string]> = {
  waiting_for_rfq_approval: [Hourglass, "marigold", "Waiting for RFQ approval"],
  active: [CircleCheck, "green", "Active"],
  blocked: [Ban, "raspberry", "Blocked"],
};

/** Shows a status as a color, an icon and a few words. */
export function Status({ status }: { status: EventStatus | SupplierStatus }) {
  const [Icon, color, label] = LOOKS[status];
  return (
    <span className={`status ${color}`}>
      <Icon aria-hidden /> {label}
    </span>
  );
}
