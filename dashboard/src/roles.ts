import type { EventStatus, SourcingEvent, ThreadStatus, User } from "./api";

/** Whether an agent is at work on the whole event, unless it has stopped. */
export function isAgentsTurn(status: EventStatus): boolean {
  return ["planning", "shortlisting", "analyzing"].includes(status);
}

/** Whether a negotiation could still go on. */
export function isUnfinished(status: ThreadStatus): boolean {
  return ["waiting_for_supplier", "negotiating", "needs_manager"].includes(status);
}

/** Whether the person runs the event's category. */
export function manages(user: User | undefined, event: SourcingEvent): boolean {
  return user?.role === "category_manager" && user.categories.includes(event.category);
}

/** Whether the person may award the event, have its award reviewed, or end it. */
export function oversees(user: User | undefined, event: SourcingEvent): boolean {
  return isDirector(user) || manages(user, event);
}

/** Whether the person has no limit on awards, in every category. */
export function isDirector(user: User | undefined): boolean {
  return user?.role === "procurement_director";
}
