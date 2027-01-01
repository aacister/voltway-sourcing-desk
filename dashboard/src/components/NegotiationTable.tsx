import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";

import type { Message, SourcingEvent, Thread } from "../api";
import { formatCost, formatMoney, formatPaymentTerms } from "../format";
import { Progress } from "./Progress";
import { ThreadState } from "./Status";
import { SupplierThread } from "./SupplierThread";
import { type Column, Table } from "./Table";

interface Props {
  event: SourcingEvent;
  isManager: boolean;
  reload: () => Promise<void>;
}

/** Every negotiation side by side, each opening to its whole conversation. */
export function NegotiationTable({ event, isManager, reload }: Props) {
  const [opened, setOpened] = useState<number[]>([]);
  const negotiationOn = (thread: Thread) =>
    event.negotiations.find((found) => found.thread_id === thread.id);
  const toggle = (id: number) => {
    setOpened(opened.includes(id) ? opened.filter((other) => other !== id) : [...opened, id]);
  };
  const columns: Column<Thread>[] = [
    {
      heading: "Supplier",
      cell: (thread) => (
        <Opener
          name={thread.supplier_name}
          isOpen={opened.includes(thread.id)}
          toggle={() => {
            toggle(thread.id);
          }}
        />
      ),
    },
    { heading: "Status", cell: (thread) => <ThreadState status={thread.status} /> },
    {
      heading: "Round",
      numeric: true,
      cell: (thread) =>
        `${String(thread.messages.at(-1)?.round ?? 1)} of ${String(negotiationOn(thread)?.last_round)}`,
    },
    { heading: "Our price", numeric: true, cell: (thread) => latestPrice(thread, "voltway") },
    { heading: "Their price", numeric: true, cell: (thread) => latestPrice(thread, "supplier") },
    { heading: "Payment", numeric: true, cell: latestPayment },
    {
      heading: "Cost of model calls",
      numeric: true,
      cell: (thread) => formatCost(negotiationOn(thread)?.cost_usd ?? "0"),
    },
  ];
  return (
    <>
      <section className="panel" aria-labelledby="negotiations">
        <h2 id="negotiations">Negotiations</h2>
        <p role="status" className="quiet">
          {event.threads.filter((thread) => latestOffer(thread, "supplier")).length} of{" "}
          {event.threads.length} suppliers have quoted.
        </p>
        {event.status === "negotiating" && <Progress event={event} />}
        <Table
          label="Negotiations"
          columns={columns}
          rows={event.threads}
          rowKey={(thread) => thread.id}
        />
      </section>
      {event.threads
        .filter((thread) => opened.includes(thread.id))
        .map((thread) => (
          <SupplierThread
            key={thread.id}
            thread={thread}
            negotiation={negotiationOn(thread)}
            isManager={isManager}
            reload={reload}
          />
        ))}
    </>
  );
}

function Opener({ name, isOpen, toggle }: { name: string; isOpen: boolean; toggle: () => void }) {
  const Icon = isOpen ? ChevronDown : ChevronRight;
  return (
    <button type="button" className="minor" aria-expanded={isOpen} onClick={toggle}>
      <Icon aria-hidden /> {name}
    </button>
  );
}

function latestOffer(thread: Thread, sender: Message["sender"]) {
  return thread.messages.findLast((message) => message.sender === sender)?.offer;
}

function latestPrice(thread: Thread, sender: Message["sender"]): string {
  const offer = latestOffer(thread, sender);
  return offer ? formatMoney(offer.unit_price, offer.currency) : "-";
}

function latestPayment(thread: Thread): string {
  const offer = latestOffer(thread, "supplier");
  return offer ? formatPaymentTerms(offer.payment_terms_days) : "-";
}
