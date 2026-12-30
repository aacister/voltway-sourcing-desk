/** Sends requests to the backend as the signed-in user. */
import { accessToken, signOut } from "./auth";

const BASE = "/api";
const UNAUTHORIZED = 401;

/** Gets a path from the backend. Signs out if the sign-in is no longer valid. */
export async function get<T>(path: string): Promise<T> {
  const token = await accessToken();
  const reply = await fetch(BASE + path, { headers: { Authorization: `Bearer ${token ?? ""}` } });
  if (reply.status === UNAUTHORIZED) await signOut();
  if (!reply.ok) throw new Error(await problem(reply));
  return (await reply.json()) as T;
}

/** Returns the backend's explanation, or a general one if it gave none. */
async function problem(reply: Response): Promise<string> {
  const isJson = reply.headers.get("content-type")?.includes("application/json");
  const body = isJson ? ((await reply.json()) as { detail?: unknown }) : {};
  return typeof body.detail === "string" ? body.detail : "Something went wrong. Please try again.";
}
