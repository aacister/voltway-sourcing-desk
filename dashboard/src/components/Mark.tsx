import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export type Color = "green" | "marigold" | "raspberry" | "cerulean";

interface Props {
  icon: LucideIcon;
  color: Color;
  /** Whether it stands for work going on now, which makes the icon pulse. */
  isWorking?: boolean;
  children: ReactNode;
}

/** A state, as a color, an icon and a few words. */
export function Mark({ icon: Icon, color, isWorking = false, children }: Props) {
  return (
    <span className={`mark ${color}${isWorking ? " working" : ""}`}>
      <Icon aria-hidden /> <span>{children}</span>
    </span>
  );
}
