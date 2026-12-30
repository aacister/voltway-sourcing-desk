import { Fragment } from "react";

/** Lists short items on as few lines as fit, without breaking inside one. */
export function Items({ items }: { items: string[] }) {
  return (
    <span className="items">
      {items.map((item, index) => (
        <Fragment key={item}>
          <span>{index < items.length - 1 ? `${item},` : item}</span>{" "}
        </Fragment>
      ))}
    </span>
  );
}
