import { Ban, CircleCheck, Send, TriangleAlert } from "lucide-react";
import { useCallback, useState } from "react";
import { Link } from "react-router";

import { approveRfq, type Candidate, listCandidates, type Prices, type Terms } from "../api";
import { formatCount, formatDays, formatPaymentTerms } from "../format";
import { whatDecides } from "../rfqFields";
import { useAction } from "../useAction";
import { useLoad } from "../useLoad";
import { Field } from "./Field";
import { Loading } from "./Loading";
import { Mark } from "./Mark";
import { Problem } from "./Problem";
import { type Column, Table } from "./Table";

const MIN_SUPPLIERS = 3;
const MAX_SUPPLIERS = 5;

const TERMS: Column<Candidate>[] = [
  {
    heading: "Supplier",
    cell: ({ supplier: s }) => (
      // A new tab, to keep what has been typed
      <Link to={`/suppliers/${s.id}`} target="_blank">
        {s.name}
      </Link>
    ),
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
  /** The RFQ and prices to approve, or nothing while a field is blank. */
  terms: Terms | undefined;
  prices: Prices | undefined;
  reload: () => Promise<void>;
}

/** Lets the category manager choose who receives the RFQ, then approve and send it. */
export function SupplierPicker(props: Props) {
  const { eventId, terms } = props;
  const [asked, setAsked] = useState("");
  const latest = terms ? whatDecides(terms) : asked; // Kept while a field is blank
  if (latest !== asked) setAsked(latest);
  // The key stays the same, so the list and the choices stay while the terms are edited
  const list = useCallback(() => listCandidates(eventId, asked), [eventId, asked]);
  const loaded = useLoad(list, eventId);
  return (
    <section className="panel" aria-labelledby="picker">
      <h2 id="picker">Choose suppliers</h2>
      <Loading loaded={loaded}>
        {(candidates) => <Choice {...props} candidates={candidates} />}
      </Loading>
    </section>
  );
}

function Choice({
  eventId,
  terms,
  prices,
  candidates,
  reload,
}: Props & { candidates: Candidate[] }) {
  const qualifying = candidates.filter((c) => c.refusals.length === 0);
  const fewest = Math.min(MIN_SUPPLIERS, qualifying.length);
  const [chosen, setChosen] = useState<string[]>([]);
  const [fewReason, setFewReason] = useState("");
  // An edited RFQ can rule out a supplier that was already chosen
  const picked = chosen.filter((id) => qualifying.some((c) => c.supplier.id === id));
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const risky = candidates.filter((c) => c.needs_risk_reason && picked.includes(c.supplier.id));
  const reasonFor = (supplierId: string) => reasons[supplierId]?.trim() ?? "";
  const lacksReason = risky.some((c) => !reasonFor(c.supplier.id));
  const isFew = qualifying.length > 0 && qualifying.length < MIN_SUPPLIERS;
  const isRightNumber = picked.length >= Math.max(fewest, 1) && picked.length <= MAX_SUPPLIERS;
  const isExplained = !lacksReason && (!isFew || fewReason.trim() !== "");
  const ready = isRightNumber && isExplained && terms !== undefined && prices !== undefined;
  const { run, busy, problem } = useAction(async () => {
    const invitations = picked.map((id) => ({
      supplier_id: id,
      risk_reason: reasonFor(id) || null,
    }));
    if (!terms || !prices) return;
    const few_suppliers_reason = isFew ? fewReason.trim() : null;
    await approveRfq(eventId, { terms, prices, few_suppliers_reason, invitations });
  }, reload);

  const toggle = (supplierId: string) => {
    setChosen(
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
      {isFew && (
        <Field
          label={`Reason for going on when only ${String(qualifying.length)} can be invited`}
          value={fewReason}
          onChange={setFewReason}
        />
      )}
      <Problem text={problem} />
      <div className="actions">
        <button type="button" disabled={!ready || busy} onClick={run}>
          <Send aria-hidden /> Approve and send
        </button>
        <span className="quiet">
          {qualifying.length === 0
            ? "No supplier qualifies for this RFQ. Change what it asks for."
            : `${String(picked.length)} picked. Choose ${String(fewest)} to ${String(MAX_SUPPLIERS)}.`}
          {lacksReason && " A high-risk supplier needs a reason."}
          {(!terms || !prices) && " Fill in every field of the RFQ and limits."}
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
