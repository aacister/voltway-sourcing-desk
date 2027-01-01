import { Plus } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";

import { startEvent, type User } from "../api";
import { formatName } from "../format";
import { useAction } from "../useAction";
import { Problem } from "./Problem";

/** Lets a category manager ask for something in their own words, which starts an event. */
export function StartEvent({ user, reload }: { user: User; reload: () => Promise<void> }) {
  const navigate = useNavigate();
  const [category, setCategory] = useState(user.categories[0] ?? "");
  const [request, setRequest] = useState("");
  const { run, busy, problem } = useAction(async () => {
    const { id } = await startEvent(category, request);
    await navigate(`/events/${id}`);
  }, reload);
  return (
    <section className="panel" aria-labelledby="start">
      <h2 id="start">Start an event</h2>
      {user.categories.length > 1 && (
        <label>
          Category
          <select
            value={category}
            onChange={(change) => {
              setCategory(change.target.value);
            }}
          >
            {user.categories.map((name) => (
              <option key={name} value={name}>
                {formatName(name)}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        What do you need, how many and by when?
        <textarea
          rows={3}
          maxLength={5000}
          value={request}
          onChange={(change) => {
            setRequest(change.target.value);
          }}
        />
      </label>
      <Problem text={problem} />
      <div className="actions">
        <button type="button" disabled={busy || request.trim() === ""} onClick={run}>
          <Plus aria-hidden /> Start event
        </button>
      </div>
    </section>
  );
}
