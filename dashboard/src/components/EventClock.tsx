import { CalendarClock, FastForward, Play } from "lucide-react";

import { A_WEEK_IN_15_SECONDS, type Clock, REAL_TIME, setClockSpeed } from "../api";
import { formatTime } from "../format";
import { useAction } from "../useAction";
import { Problem } from "./Problem";

const NAMES = {
  [REAL_TIME]: "real time",
  [A_WEEK_IN_15_SECONDS]: "a week in 15 seconds",
};

interface Props {
  eventId: string;
  clock: Clock;
  canChange: boolean;
  reload: () => Promise<void>;
}

/** The event's own date, and how fast it waits for suppliers. */
export function EventClock({ eventId, clock, canChange, reload }: Props) {
  const other = clock.speed === REAL_TIME ? A_WEEK_IN_15_SECONDS : REAL_TIME;
  const { run, busy, problem } = useAction(() => setClockSpeed(eventId, other), reload);
  const Icon = other === REAL_TIME ? Play : FastForward;
  return (
    <section aria-label="Event clock">
      <div className="actions">
        <span className="mark">
          <CalendarClock aria-hidden />
          <time dateTime={clock.time}>{formatTime(clock.time)}</time>
        </span>
        <span className="quiet">Waits for suppliers at {NAMES[clock.speed]}</span>
        {canChange && (
          <button type="button" className="minor" disabled={busy} onClick={run}>
            <Icon aria-hidden /> Switch to {NAMES[other]}
          </button>
        )}
      </div>
      <Problem text={problem} />
    </section>
  );
}
