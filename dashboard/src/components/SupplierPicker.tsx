import { Ban, CircleCheck, Send, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { approveRfq, type Candidate, listCandidates } from "../api";
import { formatCount, formatDays, formatPaymentTerms } from "../format";
import { useAction } from "../useAction";
import { useLoad } from "../useLoad";
import { Loading } from "./Loading";
import { Mark } from "./Mark";
import { Problem } from "./Problem";
import { type Column, Table } from "./Table";

const MIN_SUPPLIERS = 3;
const MAX_SUPPLIERS = 5;

const TERMS: Column<Candidate>[] = [
  {
    heading: "Supplier",
    cell: ({ supplier: s }) => <Link to={`/suppliers/${s.id}`}>{s.name}</Link>,
  },
  { heading: "May be invited", cell: (candidate) => <Eligibility candidate={candidate} /> },
  { heading: "Risk", numeric: true, cell: ({ supplier: s }) => s.risk_score },
  { heading: "Quality", numeric: true, cell: ({ supplier: s }) => s.ratings.quality.toFixed(1) },
  { heading: "Delivery", numeric: true, cell: ({ supplier: s }) => s.ratings.delivery.toFixed(1) },
  { heading: "Lead time", numeric: true, cell: ({ supplier: s }) => formatDays(s.lead_time_days) },
  {
    heading: "Payment",
    numeric: true,
    cell: ({ supplier: s }) => formatPaymentTerms(s.payment_terms_days),
  },
  {
    heading: "Minimum order",
    numeric: true,
    cell: ({ supplier: s }) => formatCount(s.min_order_quantity),
  },
];

interface Props {
  eventId: string;
  reload: () => Promise<void>;
}

/** Lets the category manager choose who receives the RFQ, then approve and send it. */
export function SupplierPicker({ eventId, reload }: Props) {
  const loaded = useLoad(listCandidates, eventId);
  return (
    <section className="panel" aria-labelledby="picker">
      <h2 id="picker">Choose suppliers</h2>
      <Loading loaded={loaded}>
        {(candidates) => <Choice eventId={eventId} candidates={candidates} reload={reload} />}
      </Loading>
    </section>
  );
}

function Choice({ eventId, candidates, reload }: Props & { candidates: Candidate[] }) {
  const [picked, setPicked] = useState<string[]>([]);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const risky = candidates.filter((c) => c.needs_risk_reason && picked.includes(c.supplier.id));
  const reasonFor = (supplierId: string) => reasons[supplierId]?.trim() ?? "";
  const lacksReason = risky.some((c) => !reasonFor(c.supplier.id));
  const ready = picked.length >= MIN_SUPPLIERS && picked.length <= MAX_SUPPLIERS && !lacksReason;
  const { run, busy, problem } = useAction(async () => {
    const invitations = picked.map((id) => ({
      supplier_id: id,
      risk_reason: reasonFor(id) || null,
    }));
    await approveRfq(eventId, invitations);
  }, reload);

  const toggle = (supplierId: string) => {
    setPicked(
      picked.includes(supplierId)
        ? picked.filter((id) => id !== supplierId)
        : [...picked, supplierId],
    );
  };
  const invite: Column<Candidate> = {
    heading: "Invite",
    cell: ({ supplier, refusals }) => (
      <input
        type="checkbox"
        aria-label={`Invite ${supplier.name}`}
        checked={picked.includes(supplier.id)}
        disabled={refusals.length > 0}
        onChange={() => {
          toggle(supplier.id);
        }}
      />
    ),
  };

  return (
    <>
      <Table
        label="Suppliers to choose from"
        columns={[invite, ...TERMS]}
        rows={candidates}
        rowKey={(c) => c.supplier.id}
      />
      {risky.map(({ supplier }) => (
        <label key={supplier.id}>
          Reason for inviting {supplier.name}, a high-risk supplier
          <input
            value={reasons[supplier.id] ?? ""}
            onChange={(change) => {
              setReasons({ ...reasons, [supplier.id]: change.target.value });
            }}
          />
        </label>
      ))}
      <Problem text={problem} />
      <div className="actions">
        <button type="button" disabled={!ready || busy} onClick={run}>
          <Send aria-hidden /> Approve and send
        </button>
        <span className="quiet">
          {picked.length} picked. Choose {MIN_SUPPLIERS} to {MAX_SUPPLIERS}.
          {lacksReason && " A high-risk supplier needs a reason."}
        </span>
      </div>
    </>
  );
}

/** Says whether the policy lets a supplier be invited, and which section decides. */
function Eligibility({ candidate: { refusals, needs_risk_reason } }: { candidate: Candidate }) {
  if (refusals.length > 0)
    return (
      <Mark icon={Ban} color="raspberry">
        {refusals.map(({ section, reason }) => `${reason} (${section})`).join(", ")}
      </Mark>
    );
  if (needs_risk_reason)
    return (
      <Mark icon={TriangleAlert} color="marigold">
        With a reason
      </Mark>
    );
  return (
    <Mark icon={CircleCheck} color="green">
      Yes
    </Mark>
  );
}
