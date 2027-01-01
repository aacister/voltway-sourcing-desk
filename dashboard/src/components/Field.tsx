interface Props {
  label: string;
  value: string;
  type?: "text" | "number" | "date";
  step?: string;
  onChange: (value: string) => void;
}

/** A labeled box to type in. */
export function Field({ label, value, type = "text", step, onChange }: Props) {
  return (
    <label>
      {label}
      <input
        type={type}
        maxLength={5000}
        step={step}
        value={value}
        onChange={(change) => {
          onChange(change.target.value);
        }}
      />
    </label>
  );
}
