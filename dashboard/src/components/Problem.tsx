/** Says what went wrong, if anything did. */
export function Problem({ text }: { text: string | undefined }) {
  if (text === undefined) return null;
  return (
    <p role="alert" className="problem">
      {text}
    </p>
  );
}
