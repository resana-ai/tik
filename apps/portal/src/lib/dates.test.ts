import { describe, expect, it } from "vitest";
import { chosenDate } from "./dates";

const form = (calendar: string, year: string, month: string, day: string) => {
  const data = new FormData();
  for (const [part, value] of Object.entries({ calendar, year, month, day })) data.set(`issued_on_${part}`, value);
  return data;
};

describe("a date chosen in three selects", () => {
  it("reads a Jalali and a Gregorian date", () => {
    expect(chosenDate(form("jalali", "1405", "1", "1"), "issued_on")).toBe("2026-03-21");
    expect(chosenDate(form("gregorian", "2026", "3", "21"), "issued_on")).toBe("2026-03-21");
  });

  it("refuses a day the month does not have, and a missing part", () => {
    expect(chosenDate(form("jalali", "1405", "7", "31"), "issued_on")).toBeUndefined();
    expect(chosenDate(form("gregorian", "2026", "2", "30"), "issued_on")).toBeUndefined();
    expect(chosenDate(form("jalali", "1405", "", "1"), "issued_on")).toBeUndefined();
  });
});
