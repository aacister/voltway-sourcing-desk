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
  { heading: "Qualifies", cell: (candidate) => <Eligibility candidate={candidate} /> },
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

/** Shows which suppliers qualify as the RFQ stands, and lets the category manager approve it. */
export function QualifyingSuppliers(props: Props) {
  const { eventId, terms } = props;
  const [asked, setAsked] = useState("");
  const latest = terms ? whatDecides(terms) : asked; // Kept while a field is blank
  if (latest !== asked) setAsked(latest);
  // The key stays the same, so the list stays while the terms are edited
  const list = useCallback(() => listCandidates(eventId, asked), [eventId, asked]);
  const loaded = useLoad(list, eventId);
  return (
    <section className="panel" aria-labelledby="qualifying">
      <h2 id="qualifying">Who qualifies</h2>
      <p className="quiet">
        Once you approve, the scout picks 3 to 5 of those that qualify, or all of them if there are
        fewer, and sends them the RFQ.
      </p>
      <Loading loaded={loaded}>
        {(candidates) => <Approve {...props} candidates={candidates} />}
      </Loading>
    </section>
  );
}

function Approve({
  eventId,
  terms,
  prices,
  candidates,
  reload,
}: Props & { candidates: Candidate[] }) {
  const [fewReason, setFewReason] = useState("");
  const qualifying = candidates.filter((c) => c.refusals.length === 0).length;
  const isFew = qualifying > 0 && qualifying < MIN_SUPPLIERS;
  const isExplained = !isFew || fewReason.trim() !== "";
  const isComplete = terms !== undefined && prices !== undefined;
  const { run, busy, problem } = useAction(async () => {
    if (!terms || !prices) return;
    const few_suppliers_reason = isFew ? fewReason.trim() : null;
    await approveRfq(eventId, { terms, prices, few_suppliers_reason });
  }, reload);
  return (
    <>
      <Table
        label="Suppliers in this category"
        columns={TERMS}
        rows={candidates}
        rowKey={(c) => c.supplier.id}
      />
      {isFew && (
        <Field
          label={`Reason for going on when only ${String(qualifying)} can be invited`}
          value={fewReason}
          onChange={setFewReason}
        />
      )}
      <Problem text={problem} />
      <div className="actions">
        <button
          type="button"
          disabled={qualifying === 0 || !isExplained || !isComplete || busy}
          onClick={run}
        >
          <Send aria-hidden /> Approve RFQ
        </button>
        <span className="quiet">
          {qualifying === 0 && "No supplier qualifies for this RFQ. Change what it asks for."}
          {!isComplete && " Fill in every field of the RFQ and limits."}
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
        Yes, but high-risk
      </Mark>
    );
  return (
    <Mark icon={CircleCheck} color="green">
      Yes
    </Mark>
  );
}
