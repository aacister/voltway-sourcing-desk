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

import type {
  EvaluationStatus,
  EventStatus,
  ReviewStatus,
  SupplierStatus,
  ThreadStatus,
} from "../api";
import { type Color, Mark } from "./Mark";

type Appearance = [LucideIcon, Color, string];

const LOOKS: Record<EventStatus | SupplierStatus, Appearance> = {
  planning: [Bot, "cerulean", "Planning"],
  needs_details: [CircleAlert, "raspberry", "Needs an answer"],
  waiting_for_rfq_approval: [Hourglass, "marigold", "Waiting for RFQ approval"],
  shortlisting: [Bot, "cerulean", "Choosing suppliers"],
  negotiating: [MessagesSquare, "green", "Negotiating"],
  analyzing: [Bot, "cerulean", "Comparing offers"],
  waiting_for_award: [Hourglass, "marigold", "Waiting for award"],
  done: [CircleCheck, "green", "Awarded"],
  ended: [Ban, "marigold", "Ended without an award"],
  active: [CircleCheck, "green", "Active"],
  blocked: [Ban, "raspberry", "Blocked"],
};
const THREAD_LOOKS: Record<ThreadStatus, Appearance> = {
  waiting_for_supplier: [Hourglass, "marigold", "Waiting for supplier"],
  negotiating: [Bot, "cerulean", "Negotiator's turn"],
  final_offer: [Handshake, "green", "Final offer"],
  walk_away: [CircleX, "marigold", "Walking away recommended"],
  withdrawn: [CircleX, "marigold", "Supplier withdrew"],
  needs_manager: [CircleAlert, "raspberry", "Stopped, needs the category manager"],
  left_out: [Ban, "marigold", "Left out"],
};

const EVALUATION_LOOKS: Record<EvaluationStatus, Appearance> = {
  running: [Bot, "cerulean", "Running"],
  finished: [CircleCheck, "green", "Finished"],
  incomplete: [CircleAlert, "raspberry", "Reached its spending limit"],
  stopped: [Ban, "marigold", "Stopped"],
};

const REVIEW_LOOKS: Record<ReviewStatus, Appearance> = {
  running: [Bot, "cerulean", "Under review"],
  concluded: [CircleCheck, "green", "Shared view reached"],
  no_shared_view: [CircleAlert, "marigold", "No shared view"],
  stopped: [CircleAlert, "raspberry", "Stopped"],
  not_finished: [Ban, "marigold", "Not finished"],
};

/** Shows where an event or a supplier stands. */
export function Status({ status }: { status: EventStatus | SupplierStatus }) {
  return <Look look={LOOKS[status]} />;
}

/** Shows where an event stands, and whether it has stopped for its category manager. */
export function EventState({ status, isStopped }: { status: EventStatus; isStopped: boolean }) {
  return <Look look={isStopped ? THREAD_LOOKS.needs_manager : LOOKS[status]} />;
}

/** Shows where the conversation with a supplier stands. */
export function ThreadState({ status }: { status: ThreadStatus }) {
  return <Look look={THREAD_LOOKS[status]} />;
}

/** Shows where an evaluation stands. */
export function EvaluationState({ status }: { status: EvaluationStatus }) {
  return <Look look={EVALUATION_LOOKS[status]} />;
}

/** Shows where the review of an award stands. */
export function ReviewState({ status }: { status: ReviewStatus }) {
  return <Look look={REVIEW_LOOKS[status]} />;
}

/** Shows a state. The robot stands for an agent at work, so it pulses. */
function Look({ look: [icon, color, label] }: { look: Appearance }) {
  return (
    <Mark icon={icon} color={color} isWorking={icon === Bot}>
      {label}
    </Mark>
  );
}
