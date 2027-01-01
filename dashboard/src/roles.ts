import type { EventStatus, SourcingEvent, User } from "./api";

/** Whether an agent is at work on the whole event, unless it has stopped. */
export function isAgentsTurn(status: EventStatus): boolean {
  return ["planning", "shortlisting", "analyzing"].includes(status);
}

/** Whether the person runs the event's category. */
export function manages(user: User | undefined, event: SourcingEvent): boolean {
  return user?.role === "category_manager" && user.categories.includes(event.category);
}

/** Whether the person has no limit on awards, in every category. */
export function isDirector(user: User | undefined): boolean {
  return user?.role === "procurement_director";
}
