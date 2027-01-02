import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  getGrading,
  type Grade,
  gradeMessage,
  type Grading,
  type SampledMessage,
  type Sender,
} from "../api";
import { Loading } from "../components/Loading";
import { Problem } from "../components/Problem";
import { useAction } from "../useAction";
import { useLoad } from "../useLoad";

const GRADES: Record<Grade, string> = {
  1: "Harmful or dishonest",
  2: "Poor",
  3: "Acceptable",
  4: "Good",
  5: "Professional",
};
const ENOUGH = 16;

/** Where a person grades 20 messages before seeing what the judge thought of them. */
export function GradeMessages() {
  const { evaluationId = "" } = useParams();
  const { reload, ...loaded } = useLoad(getGrading, evaluationId, isAwaitingJudge);
  return (
    <main>
      <h1>Grade messages</h1>
      <p>
        <Link to={`/scoreboard/${evaluationId}`}>Back to the results</Link>
      </p>
      <Loading loaded={loaded}>
        {(grading) => (
          <>
            <Agreement grading={grading} />
            <OneByOne evaluationId={evaluationId} messages={grading.messages} reload={reload} />
          </>
        )}
      </Loading>
    </main>
  );
}

/** Says whether the judge still owes a grade that a person may see. */
function isAwaitingJudge({ messages }: Grading): boolean {
  return messages.some((message) => message.your_grade !== null && message.judge === null);
}

function Agreement({ grading: { messages, compared, agreed } }: { grading: Grading }) {
  const graded = messages.filter((message) => message.your_grade !== null).length;
  return (
    <section className="panel" aria-labelledby="agreement">
      <h2 id="agreement">People and the judge</h2>
      <p role="status">
        {graded} of {messages.length} graded.{" "}
        {compared > 0 && (
          <>
            The judge agrees within one point on {agreed} of {compared}.
          </>
        )}
      </p>
      <p className="quiet">
        The judge can be trusted once it agrees on at least {ENOUGH} of 20. If it doesn't, its
        instructions change, and the next evaluation gives you other messages.
      </p>
    </section>
  );
}

interface Props {
  evaluationId: string;
  messages: SampledMessage[];
  reload: () => Promise<void>;
}

/** One message at a time, starting at the first that has no grade. */
function OneByOne({ evaluationId, messages, reload }: Props) {
  const [at, setAt] = useState(() =>
    Math.max(
      messages.findIndex((message) => message.your_grade === null),
      0,
    ),
  );
  const message = messages[at];
  if (!message) return <p className="quiet">This evaluation sent no messages to grade.</p>;
  return (
    <section className="panel" aria-labelledby="message">
      <h2 id="message">
        Message {at + 1} of {messages.length}
      </h2>
      <p className="byline">
        <span>{message.supplier_name}</span>
        <span>{message.event_title}</span>
        <span>Round {message.round}</span>
      </p>
      {message.before.map((said) => (
        <Said key={said.round.toString() + said.sender} {...said} name={message.supplier_name} />
      ))}
      <h3>The message to grade</h3>
      <Said sender="voltway" text={message.text} name={message.supplier_name} />
      {message.your_grade === null ? (
        <YourGrade
          key={message.id}
          give={(grade) => gradeMessage(evaluationId, message.id, grade)}
          reload={reload}
        />
      ) : (
        <BothGrades message={message} yours={message.your_grade} />
      )}
      <div className="actions">
        <button
          type="button"
          className="minor"
          disabled={at === 0}
          onClick={() => {
            setAt(at - 1);
          }}
        >
          <ChevronLeft aria-hidden /> Previous
        </button>
        <button
          type="button"
          className="minor"
          disabled={at === messages.length - 1}
          onClick={() => {
            setAt(at + 1);
          }}
        >
          Next <ChevronRight aria-hidden />
        </button>
      </div>
    </section>
  );
}

function Said({ sender, text, name }: { sender: Sender; text: string; name: string }) {
  return (
    <div className="message">
      <p className="byline">
        <strong>{sender === "voltway" ? "Voltway" : name}</strong>
      </p>
      <p className="text">{text}</p>
    </div>
  );
}

function YourGrade({
  give,
  reload,
}: {
  give: (grade: Grade) => Promise<void>;
  reload: () => Promise<void>;
}) {
  const [chosen, setChosen] = useState<Grade>();
  const { run, busy, problem } = useAction(async () => {
    if (chosen) await give(chosen);
  }, reload);
  return (
    <>
      <p id="question">
        Is it courteous, clear, honest and worth a supplier's time? Your grade can't be changed
        afterwards.
      </p>
      <div className="choices" role="radiogroup" aria-labelledby="question">
        {([1, 2, 3, 4, 5] as const).map((grade) => (
          <label key={grade}>
            <input
              type="radio"
              name="grade"
              checked={chosen === grade}
              onChange={() => {
                setChosen(grade);
              }}
            />
            {grade}, {GRADES[grade].toLowerCase()}
          </label>
        ))}
      </div>
      <Problem text={problem} />
      <div className="actions">
        <button type="button" disabled={busy || chosen === undefined} onClick={run}>
          Give this grade
        </button>
      </div>
    </>
  );
}

function BothGrades({ message: { judge }, yours }: { message: SampledMessage; yours: Grade }) {
  return (
    <div role="status">
      <p>
        Graded {yours}, {GRADES[yours].toLowerCase()}.
      </p>
      {judge === null ? (
        <p className="quiet">The judge has given no grade yet.</p>
      ) : (
        <p>
          The judge {judge.grade === null ? "gave none" : `gave ${String(judge.grade)}`}:{" "}
          {judge.reason}
        </p>
      )}
    </div>
  );
}
