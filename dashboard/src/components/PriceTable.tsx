import type { Message, Offer } from "../api";
import { formatMoney } from "../format";
import { Table } from "./Table";

interface Round {
  number: number;
  ours?: Offer | null;
  theirs?: Offer | null;
}

/** Our price and the supplier's, round by round. */
export function PriceTable({ messages }: { messages: Message[] }) {
  return (
    <Table
      label="Prices by round"
      rows={byRound(messages)}
      rowKey={(round) => round.number}
      columns={[
        { heading: "Round", numeric: true, cell: (round) => round.number },
        { heading: "Ours", numeric: true, cell: (round) => price(round.ours) },
        { heading: "Theirs", numeric: true, cell: (round) => price(round.theirs) },
      ]}
    />
  );
}

function byRound(messages: Message[]): Round[] {
  const offerIn = (number: number, sender: Message["sender"]) =>
    messages.find((message) => message.round === number && message.sender === sender)?.offer;
  return [...new Set(messages.map((message) => message.round))].map((number) => ({
    number,
    ours: offerIn(number, "voltway"),
    theirs: offerIn(number, "supplier"),
  }));
}

function price(offer: Offer | null | undefined): string {
  return offer ? formatMoney(offer.unit_price, offer.currency) : "-";
}
