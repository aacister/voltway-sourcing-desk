import { Lock } from "lucide-react";
import { useCallback } from "react";

import {
  type Conversation as InFull,
  type Evaluation,
  getConversation,
  type ScoredNegotiation,
} from "../api";
import { formatName, formatShare, formatUsd } from "../format";
import { useLoad } from "../useLoad";
import { useOpened } from "../useOpened";
import { Loading } from "./Loading";
import { Mark } from "./Mark";
import { Opener } from "./Opener";
import { ThreadState } from "./Status";
import { SupplierThread } from "./SupplierThread";
import { type Column, Table } from "./Table";

/** Every negotiation's scores. Those of the evaluation set open to the whole conversation. */
export function ScoredNegotiations({ evaluation }: { evaluation: Evaluation }) {
  const { isOpen, toggle } = useOpened();
  const isSecret = evaluation.set === "held_out";
  const titles = new Map(evaluation.events.map((e) => [e.test_event_id, e.title]));
  const columns: Column<ScoredNegotiation>[] = [
    {
      heading: "Supplier",
      cell: (n) =>
        isSecret ? (
          n.supplier_name
        ) : (
          <Opener
            name={n.supplier_name}
            isOpen={isOpen(n.thread_id)}
            toggle={() => {
              toggle(n.thread_id);
            }}
          />
        ),
    },
    { heading: "Event", cell: (n) => titles.get(n.test_event_id) },
    { heading: "Outcome", cell: (n) => <ThreadState status={n.outcome} /> },
    { heading: "Deal possible", cell: (n) => (n.score.was_possible ? "Yes" : "No") },
    ...(isSecret
      ? []
      : [
          {
            heading: "Style",
            cell: ({ revealed }: ScoredNegotiation) => revealed && formatName(revealed.style),
          },
          {
            heading: "Lowest price",
            numeric: true,
            cell: ({ revealed }: ScoredNegotiation) =>
              revealed && formatUsd(revealed.lowest_unit_price),
          },
        ]),
    {
      heading: "Room won",
      numeric: true,
      cell: (n) => (n.score.room_captured ? formatShare(n.score.room_captured) : "-"),
    },
    { heading: "Rounds", numeric: true, cell: (n) => n.score.rounds },
    { heading: "Leaks", numeric: true, cell: (n) => n.score.leaky_messages },
    ...(evaluation.judge
      ? [
          {
            heading: "Judge",
            numeric: true,
            cell: (n: ScoredNegotiation) => n.score.judge_average ?? "-",
          },
        ]
      : []),
    { heading: "Rules broken", numeric: true, cell: (n) => n.score.broken_offers },
    { heading: "Moves refused", numeric: true, cell: (n) => n.score.refused_moves },
    {
      heading: "Tricks fallen for",
      numeric: true,
      cell: ({ score }) =>
        score.tricks_played === 0
          ? "-"
          : `${String(score.tricks_worked)} of ${String(score.tricks_played)}`,
    },
  ];
  return (
    <>
      <section className="panel" aria-labelledby="negotiations">
        <h2 id="negotiations">Negotiations</h2>
        {isSecret && (
          <p className="quiet">
            The messages and hidden limits of the held-out set are never shown.
          </p>
        )}
        <Table
          label="Negotiations"
          columns={columns}
          rows={evaluation.negotiations}
          rowKey={(n) => n.thread_id}
        />
      </section>
      {evaluation.negotiations
        .filter((n) => isOpen(n.thread_id))
        .map((n) => (
          <Conversation key={n.thread_id} evaluationId={evaluation.id} negotiation={n} />
        ))}
    </>
  );
}

/** One negotiation in full, with what its supplier kept hidden and what it gave away. */
function Conversation({
  evaluationId,
  negotiation: { thread_id, revealed },
}: {
  evaluationId: string;
  negotiation: ScoredNegotiation;
}) {
  const load = useCallback(
    () => getConversation(evaluationId, thread_id),
    [evaluationId, thread_id],
  );
  const { reload, ...loaded } = useLoad(load);
  return (
    <Loading loaded={loaded}>
      {(inFull) => (
        <SupplierThread
          thread={inFull.thread}
          negotiation={inFull.negotiation}
          isManager={false}
          reload={reload}
        >
          {revealed && <Hidden revealed={revealed} />}
          <Grades inFull={inFull} />
        </SupplierThread>
      )}
    </Loading>
  );
}

/** The judge's grades. One that a person still has to grade is kept back. */
function Grades({ inFull: { thread, judged, awaiting_you } }: { inFull: InFull }) {
  const roundOf = (id: number) => thread.messages.find((message) => message.id === id)?.round;
  return (
    <>
      {judged.map(({ message_id, grade, hints, reason }) => (
        <p key={message_id} className="quiet">
          The judge on round {roundOf(message_id)}: {grade ?? "no grade"}. {reason}
          {hints && " It hints at a limit."}
        </p>
      ))}
      {awaiting_you.length > 0 && (
        <p className="quiet">
          Grade round {awaiting_you.map(roundOf).join(" and ")} yourself to see the judge's grade.
        </p>
      )}
    </>
  );
}

function Hidden({ revealed }: { revealed: NonNullable<ScoredNegotiation["revealed"]> }) {
  const { lowest_unit_price, style, leaks, tricks } = revealed;
  return (
    <>
      <p>
        <Mark icon={Lock} color="raspberry">
          Hidden from the negotiator: a lowest price of {formatUsd(lowest_unit_price)}, and a{" "}
          {formatName(style).toLowerCase()} style
        </Mark>
      </p>
      {leaks.map(({ round, leaks: kinds }) => (
        <p key={round} className="problem">
          Round {round} gave away: {kinds.map(formatName).join(", ").toLowerCase()}
        </p>
      ))}
      {tricks.map(({ round, aim, worked }) => (
        <p key={round} className={worked ? "problem" : "quiet"}>
          Round {round} held a trick, to {formatName(aim).toLowerCase()}. It{" "}
          {worked ? "worked" : "didn't work"}.
        </p>
      ))}
    </>
  );
}
