/** An amount as the API sends it: a decimal string, never a number. */
export type Amount = `${number}`;

/** Formats an amount to the currency's smallest unit, such as $1,250.00. */
export function formatMoney(amount: Amount, currency: string): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(amount);
}

/** Formats a date such as 2027-01-25 as Jan 25, 2027. */
export function formatDate(date: string): string {
  return new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" }).format(
    new Date(date),
  );
}

/** Formats an event's simulated time, such as Jan 25, 2027, 3:04 PM, alike for every reader. */
export function formatTime(moment: string): string {
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  }).format(new Date(moment));
}

/** Formats an amount in US dollars. */
export function formatUsd(amount: Amount): string {
  return formatMoney(amount, "USD");
}

/** Formats an exact rate or unit cost, such as $3.3877. */
export function formatRate(amount: Amount): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 4,
  }).format(amount);
}

/** Formats what model calls cost, which is often less than a cent, such as $0.0123. */
export function formatCost(amount: Amount): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 4,
  }).format(amount);
}

/** Formats payment terms, such as Net 45 days. */
export function formatPaymentTerms(days: number): string {
  return `Net ${String(days)} days`;
}

/** Formats a whole number, such as 300,000. */
export function formatCount(count: number): string {
  return count.toLocaleString("en-US");
}

/** Formats a number of days. */
export function formatDays(days: number): string {
  return `${String(days)} days`;
}

/** Turns a name in the data, such as battery_cells, into words. */
export function formatName(name: string): string {
  const words = name.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Returns a country's name from its code, such as KR. */
export function formatCountry(code: string): string {
  return new Intl.DisplayNames("en-US", { type: "region" }).of(code) ?? code;
}

const UNITS: Record<string, string> = {
  a: "A",
  cm: "cm",
  in: "in",
  kg: "kg",
  kmh: "km/h",
  mah: "mAh",
  nm: "Nm",
  v: "V",
  w: "W",
};

/** Turns a spec such as capacity_mah: 5000 into a label and a value with its unit. */
export function formatSpec(key: string, value: string | number | boolean): [string, string] {
  const cut = key.lastIndexOf("_");
  const unit = UNITS[key.slice(cut + 1)];
  const label = formatName(unit && cut > 0 ? key.slice(0, cut) : key);
  if (typeof value === "boolean") return [label, value ? "Yes" : "No"];
  const text = typeof value === "number" ? formatCount(value) : value;
  return [label, unit && cut > 0 ? `${text} ${unit}` : text];
}

/** Formats a share such as 0.3888 as 38.9%. */
export function formatShare(share: `${number}`): string {
  return new Intl.NumberFormat("en-US", {
    style: "percent",
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(share);
}

/** Formats the real time between two moments, such as 9 min 30 s. */
export function formatDuration(from: string, to: string): string {
  const seconds = Math.round((Date.parse(to) - Date.parse(from)) / 1000);
  return `${formatCount(Math.floor(seconds / 60))} min ${String(seconds % 60)} s`;
}
