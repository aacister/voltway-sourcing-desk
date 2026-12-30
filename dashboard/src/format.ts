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
