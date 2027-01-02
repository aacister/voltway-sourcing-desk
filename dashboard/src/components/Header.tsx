import { LogOut } from "lucide-react";
import { NavLink } from "react-router";

import type { User } from "../api";
import { signOut } from "../auth";
import { formatName } from "../format";
import { Brand } from "./Brand";

/** The band across the top of every page. */
export function Header({ user }: { user: User | undefined }) {
  return (
    <header>
      <Brand />
      <nav>
        <NavLink to="/events">Events</NavLink>
        <NavLink to="/suppliers">Suppliers</NavLink>
        <NavLink to="/simulations">Simulations</NavLink>
        <NavLink to="/scoreboard">Scoreboard</NavLink>
      </nav>
      {user && (
        <span className="user">
          {user.name}, {formatName(user.role).toLowerCase()}
        </span>
      )}
      <button type="button" onClick={() => void signOut()}>
        <LogOut aria-hidden /> Sign out
      </button>
    </header>
  );
}
