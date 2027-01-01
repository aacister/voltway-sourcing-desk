/** How long the tests wait for the simulated suppliers. */
export const QUOTES_ARRIVE_MS = 20_000; // The slowest takes 3 simulated days, about 7 seconds
export const NEGOTIATIONS_END_MS = 120_000; // 6 rounds at up to 7 seconds, run four at once
export const AGENTS_ANSWER_MS = 20_000; // The backend asks the agents again every 10 seconds
