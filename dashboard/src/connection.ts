/** Sends requests to the backend as the signed-in user. */
import { accessToken, signOut } from "./auth";

const BASE = "/api";
const UNAUTHORIZED = 401;
const GENERAL_PROBLEM = "Something went wrong. Please try again.";

/** Gets a path from the backend. */
export async function get<T>(path: string): Promise<T> {
  return (await (await send(path, {})).json()) as T;
}

/** Asks the backend to make something, and returns its answer. */
export async function create<T>(path: string, body: object): Promise<T> {
  return (await (await send(path, { method: "POST", body: JSON.stringify(body) })).json()) as T;
}

/** Asks the backend to do something. */
export async function post(path: string, body?: object): Promise<void> {
  await send(path, { method: "POST", body: body && JSON.stringify(body) });
}

/** Sends a request, and signs out if the sign-in is no longer valid. */
async function send(path: string, request: RequestInit): Promise<Response> {
  const token = await accessToken();
  const headers = {
    Authorization: `Bearer ${token ?? ""}`,
    ...(request.body && { "Content-Type": "application/json" }),
  };
  const reply = await fetch(BASE + path, { ...request, headers }).catch(() => {
    throw new Error(GENERAL_PROBLEM);
  });
  if (reply.status === UNAUTHORIZED) await signOut();
  if (!reply.ok) throw new Error(await problem(reply));
  return reply;
}

/** Returns the backend's explanation, or a general one if it gave none. */
async function problem(reply: Response): Promise<string> {
  const isJson = reply.headers.get("content-type")?.includes("application/json");
  const body = isJson ? ((await reply.json()) as { detail?: unknown }) : {};
  return typeof body.detail === "string" ? body.detail : GENERAL_PROBLEM;
}
