import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { signOut } from "./auth";
import { get } from "./connection";

vi.mock("./auth", () => ({ accessToken: () => Promise.resolve("a-token"), signOut: vi.fn() }));

const fetched = vi.fn<typeof fetch>();
beforeEach(() => {
  vi.stubGlobal("fetch", fetched);
});
afterEach(() => {
  vi.clearAllMocks();
});

it("sends the sign-in and returns the reply", async () => {
  fetched.mockResolvedValue(Response.json([1, 2]));
  expect(await get("/events")).toEqual([1, 2]);
  expect(fetched).toHaveBeenCalledWith("/api/events", {
    headers: { Authorization: "Bearer a-token" },
  });
  expect(signOut).not.toHaveBeenCalled();
});

it("signs out when the sign-in is refused", async () => {
  fetched.mockResolvedValue(Response.json({ detail: "Please sign in." }, { status: 401 }));
  await expect(get("/events")).rejects.toThrow("Please sign in.");
  expect(signOut).toHaveBeenCalledOnce();
});

it("gives a general message when the backend gave none", async () => {
  fetched.mockResolvedValue(new Response("Internal Server Error", { status: 500 }));
  await expect(get("/events")).rejects.toThrow("Something went wrong. Please try again.");
});
