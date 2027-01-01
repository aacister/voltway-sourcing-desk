import { CircleCheck, CircleX } from "lucide-react";
import { Link } from "react-router";

import type { ShortlistEntry } from "../api";
import { Mark } from "./Mark";

/** The suppliers that qualified, with why the scout chose each or left it out. */
export function Shortlist({ entries }: { entries: ShortlistEntry[] }) {
  return (
    <section className="panel" aria-labelledby="shortlist">
      <h2 id="shortlist">Shortlist</h2>
      {entries.map((entry) => (
        <div key={entry.supplier_id} className="message">
          <p className="byline">
            <Link to={`/suppliers/${entry.supplier_id}`}>{entry.supplier_name}</Link>
            {entry.is_chosen ? (
              <Mark icon={CircleCheck} color="green">
                Invited
              </Mark>
            ) : (
              <Mark icon={CircleX} color="marigold">
                Not invited
              </Mark>
            )}
          </p>
          <p>{entry.reason}</p>
        </div>
      ))}
    </section>
  );
}
