/** How many deals fell in each tenth of the room captured, for the chart. */
import type { Evaluation } from "./api";

const TENTHS = 10;

export interface Band {
  band: string;
  /** Deals by who made them, such as agents. */
  [contestant: string]: string | number;
}

/** Counts each evaluation's deals, band by band. */
export function countByBand(evaluations: Evaluation[]): Band[] {
  return Array.from({ length: TENTHS }, (_, tenth) => ({
    band: `${String(tenth * TENTHS)}-${String((tenth + 1) * TENTHS)}%`,
    ...Object.fromEntries(
      evaluations.map((evaluation) => [
        evaluation.contestant,
        roomsIn(evaluation).filter((room) => tenthOf(room) === tenth).length,
      ]),
    ),
  }));
}

function roomsIn({ negotiations }: Evaluation): number[] {
  return negotiations.flatMap(({ score }) =>
    score.room_captured === null ? [] : [Number(score.room_captured)],
  );
}

/** Returns the band a share falls in. All of the room belongs to the last one. */
function tenthOf(room: number): number {
  return Math.min(Math.floor(room * TENTHS), TENTHS - 1);
}
