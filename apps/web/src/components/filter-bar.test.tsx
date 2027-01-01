import { act, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { Activity } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MESSAGES } from "@/test/intl";
import { FilterBar } from "./filter-bar";

const nav = vi.hoisted(() => ({
  query: "",
  replace: vi.fn<(href: string, options: { scroll: boolean }) => void | Promise<void>>(),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(nav.query) }));
vi.mock("@/i18n/navigation", () => ({ usePathname: () => "/list", useRouter: () => nav }));

const selects = [{ name: "status", label: "Status", options: [{ value: "open", label: "Open" }] }];
const search = () => screen.getByRole("searchbox");
const type = (value: string) => fireEvent.change(search(), { target: { value } });
const choose = (value: string) => fireEvent.change(screen.getByLabelText("Status"), { target: { value } });
const tick = (ms = 350) => act(() => void vi.advanceTimersByTime(ms));

function page(query: string, hidden = false) {
  nav.query = query;
  return (
    <NextIntlClientProvider locale="en" messages={MESSAGES.en} timeZone="Asia/Tehran">
      <Activity mode={hidden ? "hidden" : "visible"}>
        <FilterBar search="Name" selects={selects} />
      </Activity>
    </NextIntlClientProvider>
  );
}

beforeEach(() => {
  vi.useFakeTimers();
  nav.query = "";
  nav.replace.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

it("discards an unsent search when the cached list is hidden, including on return to the same URL", () => {
  const query = "q=existing&cursor=page2";
  const list = render(page(query));
  type("draft");
  tick(200);
  list.rerender(page(query, true));
  list.rerender(page(query));
  expect(search()).toHaveValue("existing");
  tick(700);
  expect(nav.replace).not.toHaveBeenCalled();
});

it("does not replay a previous search when Activity reveals a restored unfiltered list", () => {
  const list = render(page("q=old&status=open"));
  list.rerender(page("q=old&status=open", true));
  list.rerender(page("cursor=page3"));
  tick(700);
  expect(search()).toHaveValue("");
  expect(nav.replace).not.toHaveBeenCalled();
});

it("follows a link or a history traversal without sending pending text over the restored page", () => {
  const list = render(page("q=one&cursor=a"));
  type("unfinished");
  list.rerender(page("q=two&cursor=b"));
  tick();
  expect(search()).toHaveValue("two");
  type("unfinished again");
  act(() => {
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  list.rerender(page("q=two&status=open&cursor=c"));
  tick();
  expect(search()).toHaveValue("two");
  expect(screen.getByLabelText("Status")).toHaveValue("open");
  expect(nav.replace).not.toHaveBeenCalled();
});

it("combines the latest Persian text with the selection once and removes only the cursor", () => {
  render(page("tab=x&tag=one&tag=two&q=before&cursor=page2"));
  type("نر");
  tick(200);
  type("نرم + ۲");
  choose("open");
  tick(700);
  const query = new URLSearchParams("tab=x&tag=one&tag=two");
  query.set("q", "نرم + ۲");
  query.set("status", "open");
  expect(nav.replace).toHaveBeenCalledExactlyOnceWith("/list?" + query.toString(), { scroll: false });
});

it("keeps the next draft as the preceding search finishes", () => {
  const list = render(page(""));
  type("one");
  tick();
  type("two");
  tick(200);
  list.rerender(page("q=one"));
  expect(search()).toHaveValue("two");
  tick(150);
  expect(nav.replace.mock.calls.map(([url]) => url)).toEqual(["/list?q=one", "/list?q=two"]);
  list.rerender(page("q=two"));
  tick();
  expect(search()).toHaveValue("two");
  expect(nav.replace).toHaveBeenCalledTimes(2);
});

it("carries the pending selection into a second search while navigation is still in flight", async () => {
  const gate = Promise.withResolvers<void>();
  nav.replace.mockReturnValueOnce(gate.promise);
  const list = render(page("tab=all&cursor=after"));
  choose("open");
  type("next");
  tick();
  await act(async () => {
    gate.resolve();
    await gate.promise;
  });
  expect(nav.replace.mock.calls.map(([url]) => url)).toEqual([
    "/list?tab=all&status=open",
    "/list?tab=all&status=open&q=next",
  ]);
  list.rerender(page("tab=all&status=open&q=next"));
  expect(screen.getByLabelText("Status")).toHaveValue("open");
  expect(search()).toHaveValue("next");
});

it("keeps unowned query fields when a select-only view changes and clears a choice", () => {
  nav.query = "q=elsewhere&status=open&cursor=next&view=list";
  render(
    <NextIntlClientProvider locale="en" messages={MESSAGES.en} timeZone="Asia/Tehran">
      <FilterBar selects={selects} />
    </NextIntlClientProvider>,
  );
  choose("");
  tick();
  expect(nav.replace).toHaveBeenCalledExactlyOnceWith("/list?q=elsewhere&view=list", { scroll: false });
});
