import type { Rfq } from "../api";
import { formatSpec } from "../format";
import type { Fields } from "../rfqFields";
import { Citations } from "./Citations";
import { Confidential } from "./Confidential";
import { Field } from "./Field";

interface Props {
  fields: Fields;
  change: (changed: Partial<Fields>) => void;
}

/** What suppliers will be told, for the category manager to correct. */
export function RfqForm({ rfq, fields, change }: Props & { rfq: Rfq }) {
  return (
    <section className="panel" aria-labelledby="rfq">
      <h2 id="rfq">Request for quotation</h2>
      <p>
        <code>{rfq.product}</code>, quoted in {rfq.currency}
      </p>
      <div className="fields">
        <Field
          label="Quantity"
          type="number"
          value={fields.quantity}
          onChange={(quantity) => {
            change({ quantity });
          }}
        />
        <Field
          label="Payment, net days"
          type="number"
          value={fields.paymentDays}
          onChange={(paymentDays) => {
            change({ paymentDays });
          }}
        />
        <Field
          label="Quote by"
          type="date"
          value={fields.quoteDeadline}
          onChange={(quoteDeadline) => {
            change({ quoteDeadline });
          }}
        />
        <Field
          label="Deliver by"
          type="date"
          value={fields.deliveryBy}
          onChange={(deliveryBy) => {
            change({ deliveryBy });
          }}
        />
        <Field
          label="Deliver to"
          value={fields.shipTo}
          onChange={(shipTo) => {
            change({ shipTo });
          }}
        />
        <Field
          label="Certifications, separated by commas"
          value={fields.certifications}
          onChange={(certifications) => {
            change({ certifications });
          }}
        />
        {Object.entries(rfq.specs).map(([name, was]) => (
          <Spec
            key={name}
            name={name}
            was={was}
            value={fields.specs[name] ?? ""}
            onChange={(value) => {
              change({ specs: { ...fields.specs, [name]: value } });
            }}
          />
        ))}
      </div>
      <Citations citations={rfq.citations} />
    </section>
  );
}

/** What the event may spend, for the category manager to set. */
export function PriceForm({ fields, change }: Props) {
  const prices: [keyof Fields & ("budget" | "target" | "walkAway" | "floor"), string][] = [
    ["budget", "Budget"],
    ["target", "Target total cost per unit"],
    ["walkAway", "Walk-away total cost per unit"],
    ["floor", "Floor unit price"],
  ];
  return (
    <section className="panel" aria-labelledby="limits">
      <h2 id="limits">Limits</h2>
      <Confidential />
      <p>
        Total cost adds freight, duty and quality risk to the price, less a credit for paying later.
      </p>
      <div className="fields">
        {prices.map(([name, label]) => (
          <Field
            key={name}
            label={`${label}, US dollars`}
            type="number"
            step="0.01"
            value={fields[name]}
            onChange={(value) => {
              change({ [name]: value });
            }}
          />
        ))}
      </div>
    </section>
  );
}

interface SpecProps {
  name: string;
  was: string | number | boolean;
  value: string;
  onChange: (value: string) => void;
}

/** One line of the specification, edited as the kind of value it is. */
function Spec({ name, was, value, onChange }: SpecProps) {
  const [label] = formatSpec(name, was);
  const unit = typeof was === "number" ? formatSpec(name, "")[1].trim() : "";
  if (typeof was !== "boolean")
    return (
      <Field
        label={unit ? `${label}, ${unit}` : label}
        type={typeof was === "number" ? "number" : "text"}
        step="any"
        value={value}
        onChange={onChange}
      />
    );
  return (
    <label>
      {label}
      <input
        type="checkbox"
        checked={value === "true"}
        onChange={(change) => {
          onChange(String(change.target.checked));
        }}
      />
    </label>
  );
}
