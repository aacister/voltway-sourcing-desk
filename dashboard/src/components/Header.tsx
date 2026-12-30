import { LogOut } from "lucide-react";
import { NavLink } from "react-router";

import { getMe } from "../api";
import { signOut } from "../auth";
import { formatName } from "../format";
import { useLoad } from "../useLoad";
import { Brand } from "./Brand";

/** The band across the top of every page. */
export function Header() {
  const { data: user } = useLoad(getMe);
  return (
    <header>
      <Brand />
      <nav>
        <NavLink to="/events">Events</NavLink>
        <NavLink to="/suppliers">Suppliers</NavLink>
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
