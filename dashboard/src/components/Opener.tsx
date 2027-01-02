import { ChevronDown, ChevronRight } from "lucide-react";

interface Props {
  name: string;
  isOpen: boolean;
  toggle: () => void;
}

/** A row's name, as a button that opens the rest of it below the table. */
export function Opener({ name, isOpen, toggle }: Props) {
  const Icon = isOpen ? ChevronDown : ChevronRight;
  return (
    <button type="button" className="minor" aria-expanded={isOpen} onClick={toggle}>
      <Icon aria-hidden /> {name}
    </button>
  );
}
