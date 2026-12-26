import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import messages from "@/i18n/messages/en.json";
import { chosenDate } from "@/lib/dates";
import { flag, list, pathId, rials } from "@/lib/form";
import { bookingTime, formatter } from "@/lib/format";
import { DateSelects } from "./date-selects";
import { PhotoInput } from "./photo-input";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it.each(["en", "fa"])("round-trips the selected certificate date for %s", (lang) => {
  const fa = lang === "fa";
  render(
    <form aria-label="Certificate">
      <label htmlFor="issue">Issued</label>
      <DateSelects locale={lang} id="issue" name="issued_on" required from={-1} to={fa ? 1 : 0} />
    </form>,
  );
  const date = () => new FormData(screen.getByRole<HTMLFormElement>("form"));
  const year = screen.getByRole<HTMLSelectElement>("combobox", { name: fa ? "سال" : "Year" });
  expect(year).toBeRequired();
  expect(year.options).toHaveLength(fa ? 4 : 3);
  fireEvent.change(year, { target: { selectedIndex: 1 } });
  fireEvent.change(screen.getByLabelText(fa ? "ماه" : "Month"), { target: { value: "3" } });
  expect(chosenDate(date(), "issued_on")).toBeUndefined();
  fireEvent.change(screen.getByLabelText("Issued"), { target: { value: "14" } });
  expect(date().get("issued_on_calendar")).toBe(fa ? "jalali" : "gregorian");
  const iso = chosenDate(date(), "issued_on");
  expect(iso).toMatch(/^\d{4}-\d\d-\d\d$/);
  if (!fa) expect(iso).toBe(year.value + "-03-14");
});

it("displays amounts in toman, rates and fallback booking times in the reader’s language", () => {
  const en = formatter("en"),
    fa = formatter("fa");
  const form = new FormData();
  form.set("toman", "۱۵٬۰۰۰");
  expect(rials(form, "toman")).toBe(150000);
  expect(rials(form, "other")).toBeUndefined();
  expect(en.money({ amount: 150000 })).toBe("15,000 Toman");
  expect(fa.money(150000)).toBe("۱۵٬۰۰۰ تومان");
  expect(en.percent(0.205, 1)).toBe("20.5%");
  expect(fa.number(25)).toBe("۲۵");
  expect(fa.digits("009")).toBe("۰۰۹");
  expect(en.list(["One", null, "Two"])).toBe("One, Two");
  expect(fa.list(["الف", "ب"])).toBe("الف، ب");
  const at = "2026-06-12T06:00:00Z";
  expect(bookingTime({ starts_at: at }, en)).toBe(en.dateTime(at));
  expect(bookingTime({ display: "Monday" }, fa)).toBe("Monday");
  expect(en.time(at)).not.toBe("—");
  expect(fa.date(at)).not.toBe("—");
  for (const value of [
    en.money(null),
    fa.percent(undefined),
    en.time(null),
    fa.dateTime(null),
    fa.date(undefined),
    bookingTime({}, en),
  ]) {
    expect(value).toBe("—");
  }
});

it("keeps repeated selected ids and treats an omitted checkbox as off", () => {
  const form = new FormData();
  form.append("id", "degree");
  form.append("id", "");
  form.append("id", "reference");
  expect(list(form, "id")).toEqual(["degree", "reference"]);
  expect(pathId(form, "id")).toBe("degree");
  expect(() => pathId(form, "missing")).toThrow("Invalid missing");
  expect(flag(form, "checked")).toBe(false);
  form.set("checked", "on");
  expect(flag(form, "checked")).toBe(true);
  form.set("checked", "true");
  expect(flag(form, "checked")).toBe(true);
});

function scanner() {
  const bitmap = { width: 3200, height: 1800, close: vi.fn() };
  const drawImage = vi.fn();
  vi.stubGlobal("createImageBitmap", vi.fn().mockResolvedValue(bitmap));
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    drawImage,
  } as unknown as CanvasRenderingContext2D);
  const encode = vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(() => {});
  const items: File[] = [];
  vi.stubGlobal(
    "DataTransfer",
    class {
      files = items;
      items = { add: (file: File) => items.push(file) };
    },
  );
  render(
    <NextIntlClientProvider locale="en" messages={messages} timeZone="UTC">
      <PhotoInput name="doc" label="Document" required />
    </NextIntlClientProvider>,
  );
  const field = screen.getByLabelText<HTMLInputElement>("Document");
  const choose = (file: File) => fireEvent.change(field, { target: { files: [file] } });
  const image = new File([new Uint8Array(4096)], "record.png", { type: "image/png" });
  const pdf = new File(["paper"], "record.pdf", { type: "application/pdf" });
  async function finish(size: number) {
    const resolve = encode.mock.calls[0]?.[0];
    if (!resolve) throw new Error("No pending encoder");
    await act(async () => resolve(new Blob([new Uint8Array(size)], { type: "image/jpeg" })));
  }
  return { bitmap, drawImage, field, choose, image, pdf, encode, finish };
}

it("never replaces a more recent document with an earlier image", async () => {
  const { field, bitmap, image, pdf, choose, encode, finish } = scanner();
  choose(image);
  await waitFor(() => expect(encode).toHaveBeenCalledTimes(1));
  choose(pdf);
  await finish(1024);
  expect(field.files?.[0]).toBe(pdf);
  expect(screen.getByText(messages.photo.hint)).toBeVisible();
  expect(bitmap.close).toHaveBeenCalledOnce();
});

it.each([1024, 8192])("offers a replacement only when the newly encoded image is smaller (%d bytes)", async (size) => {
  const { field, bitmap, drawImage, image, pdf, choose, encode, finish } = scanner();
  expect(field).toBeRequired();
  choose(image);
  await waitFor(() => expect(encode).toHaveBeenCalledOnce());
  expect(drawImage).toHaveBeenCalledWith(bitmap, 0, 0, 1600, 900);
  await finish(size);
  expect(field.files?.[0]?.name).toBe(size < image.size ? "record.jpg" : image.name);
  expect(screen.getByText(size < image.size ? "Ready: 1 KB." : "Ready: 4 KB.")).toBeVisible();
  choose(pdf);
  expect(screen.getByText(messages.photo.hint)).toBeVisible();
});
