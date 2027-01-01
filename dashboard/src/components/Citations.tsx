import type { Rfq } from "../api";

/** The policy and spec library sections that an RFQ is based on. */
export function Citations({ citations }: Pick<Rfq, "citations">) {
  if (citations.length === 0) return null;
  return (
    <p className="quiet">
      Based on{" "}
      {citations.map(({ id, title }, index) => (
        <span key={id}>
          {index > 0 && ", "}
          <code>{id}</code> {title}
        </span>
      ))}
    </p>
  );
}
