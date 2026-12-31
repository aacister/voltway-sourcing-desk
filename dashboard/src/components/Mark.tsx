import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export type Color = "green" | "marigold" | "raspberry" | "cerulean";

interface Props {
  icon: LucideIcon;
  color: Color;
  children: ReactNode;
}

/** A state, as a color, an icon and a few words. */
export function Mark({ icon: Icon, color, children }: Props) {
  return (
    <span className={`mark ${color}`}>
      <Icon aria-hidden /> <span>{children}</span>
    </span>
  );
}
