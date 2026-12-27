import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { renderUI, MESSAGES, translator } from "@/test/intl";
import { ActionButton } from "./action-form";
import { FilterBar } from "./filter-bar";
import { Pager, param } from "./pager";

const router = { replace: vi.fn() };
let query = "";
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(query) }));
vi.mock("@/i18n/navigation", () => ({ Link: "a", useRouter: () => router, usePathname: () => "/records" }));
vi.mock("next-intl/server", () => ({ getTranslations: async (ns: string) => translator(ns, "en") }));
vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));
beforeEach(() => {
  query = "cursor=opaque&state=open";
  router.replace.mockReset();
});
afterEach(() => {
  vi.useRealTimers();
});

it("waits for a search term, replaces the cursor and retains the other filters", () => {
  vi.useFakeTimers();
  renderUI(<FilterBar search="" />, "fa");
  const field = screen.getByRole("searchbox", { name: MESSAGES.fa.common.search });
  fireEvent.change(field, { target: { value: "کم" } });
  act(() => {
    vi.advanceTimersByTime(150);
  });
  fireEvent.change(field, { target: { value: "کمک + ۲" } });
  act(() => {
    vi.advanceTimersByTime(240);
  });
  expect(router.replace).not.toHaveBeenCalled();
  act(() => {
    vi.advanceTimersByTime(110);
  });
  expect(router.replace).toHaveBeenCalledExactlyOnceWith(
    "/records?" + new URLSearchParams({ state: "open", q: "کمک + ۲" }).toString(),
    { scroll: false },
  );
});

it("clears a selected filter without a remaining cursor or an empty question mark", () => {
  renderUI(
    <FilterBar
      selects={[
        {
          name: "state",
          label: "Status",
          options: [
            { value: "open", label: "Open" },
            { value: "closed", label: "Closed" },
          ],
        },
      ]}
    />,
    "en",
  );
  const select = screen.getByRole("combobox", { name: "Status" });
  expect(select).toHaveValue("open");
  fireEvent.change(select, { target: { value: "closed" } });
  expect(router.replace).toHaveBeenLastCalledWith("/records?state=closed", { scroll: false });
  fireEvent.change(select, { target: { value: "" } });
  expect(router.replace).toHaveBeenLastCalledWith("/records", { scroll: false });
  expect(screen.queryByRole("searchbox")).toBeNull();
});

it("preserves duplicate values in a link and removes the opaque cursor from the first page", async () => {
  const params = { q: ["a+b", "other"], cursor: "old", ignored: undefined, state: "pending" };
  renderUI(<>{await Pager({ path: "/records", params, next: "next+=" })}</>, "en");
  const hrefs = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(hrefs).toEqual([
    "/records?q=a%2Bb&q=other&state=pending",
    "/records?q=a%2Bb&q=other&state=pending&cursor=next%2B%3D",
  ]);
  expect(param(params, "q")).toBe("a+b");
  expect(param({ q: "" }, "q")).toBeUndefined();
  expect(param({}, "q")).toBeUndefined();
  expect(await Pager({ path: "/records", params: {} })).toBeNull();
});

it("keeps first and last page actions independently usable", async () => {
  const start = renderUI(<>{await Pager({ path: "/records", params: {}, next: "x" })}</>, "en");
  expect(screen.getByRole("link")).toHaveAttribute("href", "/records?cursor=x");
  start.unmount();
  renderUI(<>{await Pager({ path: "/records", params: { cursor: "x" } })}</>, "en");
  expect(screen.getByRole("link")).toHaveAttribute("href", "/records");
});

it("requires confirmation and preserves the operation key during a retry", async () => {
  const action = vi.fn(async (data: FormData) => ({ ok: true as const, message: String(data.get("id")) }));
  const first = { ok: false as const, error: { title: "Paused", status: 409 } };
  const calls: FormData[] = [];
  renderUI(
    <ActionButton
      fields={{ id: "row" }}
      confirm={{ title: "Proceed?", label: "Apply" }}
      action={async (data) => {
        calls.push(data);
        return calls.length === 1 ? first : action(data);
      }}
    >
      Review
    </ActionButton>,
    "en",
  );
  const open = screen.getByRole("button", { name: "Review" });
  fireEvent.click(open);
  const modal = await screen.findByRole("alertdialog");
  expect(calls).toHaveLength(0);
  const submit = () => within(modal).getByRole("button", { name: "Apply" });
  fireEvent.click(submit());
  await waitFor(() => expect(calls).toHaveLength(1));
  await waitFor(() => expect(submit()).toBeEnabled());
  fireEvent.click(submit());
  await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
  expect(action).toHaveBeenCalledTimes(1);
  expect(calls[0]!.get("id")).toBe("row");
  expect(calls[0]!.get("_idem")).toBeTruthy();
  expect(calls[1]!.get("_idem")).toBe(calls[0]!.get("_idem"));
});

it("creates a fresh operation key for the next successful action", async () => {
  const keys: FormDataEntryValue[] = [];
  renderUI(
    <ActionButton
      action={async (data) => {
        keys.push(data.get("_idem")!);
        return { ok: true };
      }}
      success="Saved"
    >
      Apply
    </ActionButton>,
    "en",
  );
  const submit = screen.getByRole("button", { name: "Apply" });
  fireEvent.click(submit);
  await waitFor(() => expect(submit).toBeEnabled());
  fireEvent.click(submit);
  await waitFor(() => expect(new Set(keys).size).toBe(2));
});
