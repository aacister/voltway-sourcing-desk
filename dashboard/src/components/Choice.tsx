interface Props<T extends string> {
  label: string;
  /** Each choice, and the words for it. */
  options: Record<T, string>;
  value: T;
  choose: (value: T) => void;
}

/** A labeled list to choose one thing from. */
export function Choice<T extends string>({ label, options, value, choose }: Props<T>) {
  return (
    <label>
      {label}
      <select
        value={value}
        onChange={(change) => {
          choose(change.target.value as T);
        }}
      >
        {Object.entries<string>(options).map(([name, words]) => (
          <option key={name} value={name}>
            {words}
          </option>
        ))}
      </select>
    </label>
  );
}
