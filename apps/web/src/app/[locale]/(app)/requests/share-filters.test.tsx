import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { requestViewHref } from "@/lib/request-views";
import { ShareFilters } from "./share-filters";

const values = {
  name: "Private view",
  id: "pin_secret",
  q: "لیلا",
  selected: "candidate_2",
  cursor: "id_33",
  status: "in_progress",
  check_status: "awaiting_input",
  overdue: false,
  sort: "due",
};
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it.each(["fa", "en"])("copies only portable filters in %s and keeps my own query private", async (locale) => {
  const fa = locale === "fa";
  const path = (fa ? "" : "/en") + "/requests?status=in_progress&check_status=awaiting_input&sort=due&overdue=false";
  expect(requestViewHref(locale, values, "share")).toBe(path);
  expect(requestViewHref(locale, values, "private")).toBe(path + "&q=" + encodeURIComponent("لیلا"));
  const writeText = vi.fn(async () => {});
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  render(<ShareFilters href={path} fa={fa} />);
  fireEvent.click(screen.getByRole("button"));
  expect(await screen.findByText(fa ? "پیوند کپی شد" : "Link copied")).toBeVisible();
  expect(writeText).toHaveBeenCalledWith(path);
});

it("shows a selectable, equally private link if clipboard access is denied", async () => {
  vi.stubGlobal("navigator", { clipboard: { writeText: vi.fn().mockRejectedValue(new Error("Permission denied")) } });
  const path = requestViewHref("en", { ...values, status: "person-id", sort: "due&q=private" }, "share");
  render(<ShareFilters href={path} fa={false} />);
  fireEvent.click(screen.getByRole("button"));
  expect(await screen.findByRole("textbox")).toHaveValue("/en/requests?check_status=awaiting_input&overdue=false");
});
