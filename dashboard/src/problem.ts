/** Returns what went wrong, in words. */
export function problemIn(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
