import { jalaliMonthLength, jalaliToIso } from "@resana/ui/jalali";

/**
 * The date of three selects (`<name>_year`, `_month`, `_day`), as an ISO calendar date. The form says
 * which calendar it showed. `undefined` when a part is missing or there is no such day.
 */
export function chosenDate(form: FormData, name: string): string | undefined {
  const [y, m, d] = ["year", "month", "day"].map((part) => Number(form.get(`${name}_${part}`) || 0)) as [
    number,
    number,
    number,
  ];
  if (!y || !m || !d) return undefined;
  if (form.get(`${name}_calendar`) === "jalali")
    return m <= 12 && d <= jalaliMonthLength(y, m) ? jalaliToIso(y, m, d) : undefined;
  const date = new Date(Date.UTC(y, m - 1, d));
  return date.getUTCMonth() === m - 1 ? date.toISOString().slice(0, 10) : undefined;
}
