import type { Message, Offer, Thread } from "./api";

/** The last offer one side made. A supplier that withdraws leaves a message with none. */
export function latestOffer(thread: Thread, sender: Message["sender"]): Offer | undefined {
  return (
    thread.messages.findLast((message) => message.sender === sender && message.offer)?.offer ??
    undefined
  );
}
