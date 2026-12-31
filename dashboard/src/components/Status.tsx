import {
  Ban,
  Bot,
  CircleAlert,
  CircleCheck,
  CircleX,
  Handshake,
  Hourglass,
  type LucideIcon,
  MessagesSquare,
} from "lucide-react";

import type { EventStatus, SupplierStatus, ThreadStatus } from "../api";
import { type Color, Mark } from "./Mark";

type Appearance = [LucideIcon, Color, string];

const LOOKS: Record<EventStatus | SupplierStatus, Appearance> = {
  waiting_for_rfq_approval: [Hourglass, "marigold", "Waiting for RFQ approval"],
  negotiating: [MessagesSquare, "green", "Negotiating"],
  active: [CircleCheck, "green", "Active"],
  blocked: [Ban, "raspberry", "Blocked"],
};
const THREAD_LOOKS: Record<ThreadStatus, Appearance> = {
  waiting_for_supplier: [Hourglass, "marigold", "Waiting for supplier"],
  quoted: [CircleCheck, "green", "Quoted"],
  negotiating: [Bot, "cerulean", "Negotiator's turn"],
  final_offer: [Handshake, "green", "Final offer"],
  walk_away: [CircleX, "marigold", "Walking away recommended"],
  needs_manager: [CircleAlert, "raspberry", "Stopped, needs the category manager"],
};

/** Shows where an event or a supplier stands. */
export function Status({ status }: { status: EventStatus | SupplierStatus }) {
  return <Look look={LOOKS[status]} />;
}

/** Shows where the conversation with a supplier stands. */
export function ThreadState({ status }: { status: ThreadStatus }) {
  return <Look look={THREAD_LOOKS[status]} />;
}

function Look({ look: [icon, color, label] }: { look: Appearance }) {
  return (
    <Mark icon={icon} color={color}>
      {label}
    </Mark>
  );
}
