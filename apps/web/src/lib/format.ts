import {
  formatDate,
  formatDateTime,
  formatNumber,
  formatPercent,
  formatTime,
  formatToman,
  type Locale,
  localizeDigits,
} from "@resana/ui/format";

/** One object with every display formatter for a locale (Persian digits, Jalali dates, Toman). */
export function formatter(locale: string) {
  const l: Locale = locale === "en" ? "en" : "fa";
  return {
    locale: l,
    number: (value: number) => formatNumber(value, l),
    percent: (ratio: number | null | undefined, digits = 0) => (ratio == null ? "—" : formatPercent(ratio, l, digits)),
    /** Rials (the API's integer money) → "۱۵٬۰۰۰٬۰۰۰ تومان". */
    money: (money: { amount: number } | number | null | undefined) =>
      money == null ? "—" : formatToman(typeof money === "number" ? money : money.amount, l),
    date: (iso: string | null | undefined) => (iso ? formatDate(iso, l) : "—"),
    dateTime: (iso: string | null | undefined) => (iso ? formatDateTime(iso, l) : "—"),
    time: (iso: string | null | undefined) => (iso ? formatTime(iso, l) : "—"),
    digits: (value: string | number) => localizeDigits(value, l),
    /** A short list on one line, with the comma of the language. */
    list: (items: readonly (string | null | undefined)[]) =>
      items.filter((item): item is string => Boolean(item)).join(l === "fa" ? "، " : ", "),
  };
}

export type Formatter = ReturnType<typeof formatter>;

/** A booking's time in the reader's language; the API's own text when it sent no start time. */
export function bookingTime(booking: { starts_at?: string | null; display?: unknown }, f: Formatter): string {
  return booking.starts_at ? f.dateTime(booking.starts_at) : String(booking.display ?? "—");
}
