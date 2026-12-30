import { LogIn } from "lucide-react";
import { useActionState } from "react";

import { signIn } from "../auth";
import { Brand } from "../components/Brand";

interface Attempt {
  email: string;
  problem?: string;
}

/** Signs in with an email address and password. */
export function SignIn() {
  const [last, submit, busy] = useActionState(
    async (_previous: Attempt, form: FormData): Promise<Attempt> => {
      const email = form.get("email") as string;
      return { email, problem: await signIn(email, form.get("password") as string) };
    },
    { email: "" },
  );
  return (
    <main className="sign-in">
      <form className="panel" action={submit}>
        <h1>
          <Brand />
        </h1>
        <p className="tagline">Every event, properly negotiated.</p>
        <label>
          Email
          <input
            name="email"
            type="email"
            autoComplete="username"
            defaultValue={last.email}
            required
          />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {last.problem && (
          <p role="alert" className="problem">
            {last.problem}
          </p>
        )}
        <button type="submit" disabled={busy}>
          <LogIn aria-hidden /> Sign in
        </button>
      </form>
    </main>
  );
}
