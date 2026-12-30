import { beforeEach, expect, it, vi } from "vitest";

import { accessToken, signIn, signOut, watchSignIn } from "./auth";

const auth = vi.hoisted(() => ({
  signInWithPassword: vi.fn(),
  signOut: vi.fn(),
  getSession: vi.fn(),
  onAuthStateChange: vi.fn(),
}));
vi.mock("@supabase/supabase-js", () => ({ createClient: () => ({ auth }) }));

beforeEach(() => {
  vi.resetAllMocks();
});

it("explains a wrong password apart from any other problem", async () => {
  auth.signInWithPassword.mockResolvedValueOnce({ error: null });
  expect(await signIn("a@v.example", "right")).toBeUndefined();
  auth.signInWithPassword.mockResolvedValueOnce({ error: { code: "invalid_credentials" } });
  expect(await signIn("a@v.example", "wrong")).toBe("That email and password don't match.");
  auth.signInWithPassword.mockResolvedValueOnce({ error: { code: "over_request_rate_limit" } });
  expect(await signIn("a@v.example", "right")).toMatch(/isn't available/);
});

it("signs out of this browser only", async () => {
  await signOut();
  expect(auth.signOut).toHaveBeenCalledWith({ scope: "local" });
});

it("returns the token of the current session, if there is one", async () => {
  auth.getSession.mockResolvedValueOnce({
    data: { session: { access_token: "a-token" } },
    error: null,
  });
  expect(await accessToken()).toBe("a-token");
  auth.getSession.mockResolvedValueOnce({ data: { session: null }, error: null });
  expect(await accessToken()).toBeUndefined();
});

it("throws when the sign-in can't be refreshed, rather than losing it", async () => {
  auth.getSession.mockResolvedValueOnce({ data: { session: null }, error: { name: "Offline" } });
  await expect(accessToken()).rejects.toThrow(/isn't available/);
});

it("reports each change until it is stopped", () => {
  const unsubscribe = vi.fn();
  auth.onAuthStateChange.mockReturnValue({ data: { subscription: { unsubscribe } } });
  const report = vi.fn();
  const stop = watchSignIn(report);
  const change = auth.onAuthStateChange.mock.calls[0]?.[0] as (event: string, s: unknown) => void;
  change("SIGNED_IN", { user: { id: "maya" } });
  change("SIGNED_OUT", null);
  expect(report.mock.calls).toEqual([["maya"], [null]]);
  stop();
  expect(unsubscribe).toHaveBeenCalledOnce();
});
