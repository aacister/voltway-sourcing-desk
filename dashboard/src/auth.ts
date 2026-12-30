/** Signing in, on Supabase Auth. The only module that uses supabase-js. */
import { createClient } from "@supabase/supabase-js";

const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY,
);

const UNAVAILABLE = "Sign-in isn't available right now. Please try again.";

/** Signs in, and returns what went wrong, if anything. */
export async function signIn(email: string, password: string): Promise<string | undefined> {
  const { error } = await supabase.auth.signInWithPassword({ email, password });
  if (!error) return undefined;
  return error.code === "invalid_credentials"
    ? "That email and password don't match."
    : UNAVAILABLE;
}

/** Signs out of this browser. */
export async function signOut(): Promise<void> {
  await supabase.auth.signOut({ scope: "local" });
}

/** Returns the current access token, refreshed if it has expired. Throws if Supabase can't be reached. */
export async function accessToken(): Promise<string | undefined> {
  const { data, error } = await supabase.auth.getSession();
  if (error) throw new Error(UNAVAILABLE);
  return data.session?.access_token;
}

/** Reports the id of the signed-in user, or null, now and on every change. Returns a function to stop. */
export function watchSignIn(report: (userId: string | null) => void): () => void {
  const { data } = supabase.auth.onAuthStateChange((_event, session) => {
    report(session?.user.id ?? null);
  });
  return () => {
    data.subscription.unsubscribe();
  };
}
