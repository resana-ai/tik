import { localizeDigits } from "@resana/ui/format";
import { isoToJalali, JALALI_MONTHS_FA, todayIsoInTehran } from "@resana/ui/jalali";
import { NativeSelect } from "@resana/ui/select";
import { CalendarDays } from "lucide-react";

const GREGORIAN = Array.from({ length: 12 }, (_, i) =>
  new Intl.DateTimeFormat("en", { month: "long", timeZone: "UTC" }).format(Date.UTC(2026, i, 1)),
);

/** Day, month and year in the reader's calendar; works without a script. Read it back with `chosenDate`. */
export function DateSelects({
  id,
  name,
  locale,
  required,
  from,
  to,
}: {
  id: string;
  name: string;
  locale: string;
  required?: boolean;
  from: number;
  to: number;
}) {
  const fa = locale === "fa";
  const today = todayIsoInTehran();
  const now = fa ? isoToJalali(today).jy : Number(today.slice(0, 4));
  const first = to > 0 ? now + from : now + to;
  const years = Array.from({ length: to - from + 1 }, (_, i) => (to > 0 ? first + i : first - i));
  const digits = (value: number) => localizeDigits(value, fa ? "fa" : "en");
  return (
    <div className="flex items-center gap-2">
      <CalendarDays aria-hidden className="size-4 shrink-0 text-muted" />
      <input type="hidden" name={`${name}_calendar`} value={fa ? "jalali" : "gregorian"} />
      <NativeSelect id={id} name={`${name}_day`} required={required} defaultValue="">
        <option value="">{fa ? "روز" : "Day"}</option>
        {Array.from({ length: 31 }, (_, i) => (
          <option key={i} value={i + 1}>
            {digits(i + 1)}
          </option>
        ))}
      </NativeSelect>
      <NativeSelect name={`${name}_month`} required={required} defaultValue="" aria-label={fa ? "ماه" : "Month"}>
        <option value="">{fa ? "ماه" : "Month"}</option>
        {(fa ? JALALI_MONTHS_FA : GREGORIAN).map((month, i) => (
          <option key={month} value={i + 1}>
            {month}
          </option>
        ))}
      </NativeSelect>
      <NativeSelect name={`${name}_year`} required={required} defaultValue="" aria-label={fa ? "سال" : "Year"}>
        <option value="">{fa ? "سال" : "Year"}</option>
        {years.map((year) => (
          <option key={year} value={year}>
            {digits(year)}
          </option>
        ))}
      </NativeSelect>
    </div>
  );
}
