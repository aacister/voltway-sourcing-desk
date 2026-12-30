import { Ban, CircleCheck, Hourglass, type LucideIcon, MessagesSquare } from "lucide-react";

import type { EventStatus, SupplierStatus, ThreadStatus } from "../api";
import { type Color, Mark } from "./Mark";

type AnyStatus = EventStatus | ThreadStatus | SupplierStatus;

const LOOKS: Record<AnyStatus, [LucideIcon, Color, string]> = {
  waiting_for_rfq_approval: [Hourglass, "marigold", "Waiting for RFQ approval"],
  negotiating: [MessagesSquare, "green", "Negotiating"],
  waiting_for_supplier: [Hourglass, "marigold", "Waiting for supplier"],
  quoted: [CircleCheck, "green", "Quoted"],
  active: [CircleCheck, "green", "Active"],
  blocked: [Ban, "raspberry", "Blocked"],
};

/** Shows where a record stands. */
export function Status({ status }: { status: AnyStatus }) {
  const [icon, color, label] = LOOKS[status];
  return (
    <Mark icon={icon} color={color}>
      {label}
    </Mark>
  );
}
