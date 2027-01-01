import { type ReactNode, useState } from "react";

import type { Rfq, SourcingEvent } from "../api";
import { changeFields, type Fields, fieldsOf, readPrices, readTerms } from "../rfqFields";
import { PriceForm, RfqForm } from "./RfqForm";
import { SupplierPicker } from "./SupplierPicker";

interface Props {
  event: SourcingEvent;
  rfq: Rfq;
  reload: () => Promise<void>;
  /** What to show above the limits. */
  children: ReactNode;
}

/** Lets the category manager correct the RFQ and prices, choose suppliers, and approve it all. */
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
      <SupplierPicker
        eventId={event.id}
        terms={readTerms(fields, rfq)}
        prices={readPrices(fields)}
        reload={reload}
      />
    </>
  );
}
