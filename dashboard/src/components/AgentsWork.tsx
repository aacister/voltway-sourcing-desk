import { RotateCcw, Send } from "lucide-react";
import { useState } from "react";

import { answerQuestion, type Question, type SourcingEvent, tryEventAgain } from "../api";
import { useAction } from "../useAction";
import { ActionButton } from "./ActionButton";
import { Problem } from "./Problem";

interface Props {
  event: SourcingEvent;
  isManager: boolean;
  reload: () => Promise<void>;
}

const DOING: Partial<Record<SourcingEvent["status"], string>> = {
  planning: "The planner is turning the request into an RFQ.",
  shortlisting: "The scout is choosing which suppliers to invite.",
  analyzing: "The analyst is comparing the final offers.",
};

/** What an agent is doing with the event, and what it needs from the category manager. */
export function AgentsWork({ event, isManager, reload }: Props) {
  if (event.stop_reason !== null)
    return (
      <section className="panel" aria-labelledby="stopped">
        <h2 id="stopped">Stopped</h2>
        <p className="problem">{event.stop_reason}</p>
        {isManager && (
          <ActionButton
            icon={RotateCcw}
            label="Try again"
            act={() => tryEventAgain(event.id)}
            reload={reload}
          />
        )}
      </section>
    );
  const doing = DOING[event.status];
  if (doing)
    return (
      <p role="status" className="quiet">
        {doing}
      </p>
    );
  const open = event.questions.find((asked) => asked.answer === null);
  if (!open || event.status !== "needs_details") return null;
  return (
    <section className="panel" aria-labelledby="question">
      <h2 id="question">The planner needs to know</h2>
      <p className="text">{open.question}</p>
      {isManager && <Answer key={open.id} eventId={event.id} question={open} reload={reload} />}
    </section>
  );
}

interface AnswerProps {
  eventId: string;
  question: Question;
  reload: () => Promise<void>;
}

function Answer({ eventId, question, reload }: AnswerProps) {
  const [answer, setAnswer] = useState("");
  const { run, busy, problem } = useAction(
    () => answerQuestion(eventId, question.id, answer),
    reload,
  );
  return (
    <>
      <label>
        Your answer
        <textarea
          rows={3}
          maxLength={5000}
          value={answer}
          onChange={(change) => {
            setAnswer(change.target.value);
          }}
        />
      </label>
      <Problem text={problem} />
      <div className="actions">
        <button type="button" disabled={busy || answer.trim() === ""} onClick={run}>
          <Send aria-hidden /> Send answer
        </button>
      </div>
    </>
  );
}
