import type { Citation } from "../api";

/** The policy and spec library sections that an agent's work is based on. */
export function Citations({ citations }: { citations: Citation[] }) {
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
