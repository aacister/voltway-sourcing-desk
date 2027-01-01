import { type ReactNode, useState } from "react";

import type { Rfq, SourcingEvent } from "../api";
import { changeFields, type Fields, fieldsOf, readPrices, readTerms } from "../rfqFields";
import { QualifyingSuppliers } from "./QualifyingSuppliers";
import { PriceForm, RfqForm } from "./RfqForm";

interface Props {
  event: SourcingEvent;
  rfq: Rfq;
  reload: () => Promise<void>;
  /** What to show above the limits. */
  children: ReactNode;
}

/** Lets the category manager correct the RFQ and prices, and approve both. */
export function RfqApproval({ event, rfq, reload, children }: Props) {
  const [fields, setFields] = useState(() => fieldsOf(event, rfq));
  const change = (changed: Partial<Fields>) => {
    setFields(changeFields(fields, changed));
  };
  return (
    <>
      <div className="columns">
        <RfqForm rfq={rfq} fields={fields} change={change} />
        <div>
          {children}
          <PriceForm fields={fields} change={change} />
        </div>
      </div>
      <QualifyingSuppliers
        eventId={event.id}
        terms={readTerms(fields, rfq)}
        prices={readPrices(fields)}
        reload={reload}
      />
    </>
  );
}
