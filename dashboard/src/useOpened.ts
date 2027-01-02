import { useState } from "react";

/** Keeps which rows of a table are open. */
export function useOpened() {
  const [opened, setOpened] = useState<number[]>([]);
  const isOpen = (id: number) => opened.includes(id);
  const toggle = (id: number) => {
    setOpened(isOpen(id) ? opened.filter((other) => other !== id) : [...opened, id]);
  };
  return { isOpen, toggle };
}
