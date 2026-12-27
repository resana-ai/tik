import { act, render, screen } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { SectionEvidence } from "./report-view";
import { ShareExpiry } from "./share-expiry";

let language: "en" | "fa" = "en";
vi.mock("next-intl/server", () => ({
  getLocale: async () => language,
  getTranslations: async () =>
    createTranslator({
      locale: language,
      messages: language === "en" ? en : fa,
      namespace: "report",
    }),
}));

afterEach(() => {
  vi.useRealTimers();
});

it.each(["en", "fa"] as const)("shows the approved source, method and completion time in %s", async (locale) => {
  language = locale;
  const completed = "2026-11-01T06:00:00Z";
  const section = {
    type: "identity" as const,
    status: "completed",
    check_id: "private-id",
    method: "provider_otp",
    source: "Registry A",
    completed_at: completed,
  };
  const { container } = render(await SectionEvidence({ section }));
  expect(screen.getByText("Registry A")).toBeVisible();
  expect(screen.getByText("provider_otp")).toBeVisible();
  expect(container.querySelector("time")).toHaveAttribute("datetime", completed);
  expect(container.querySelector("time")).toHaveTextContent(locale === "en" ? "09:30" : "۹:۳۰");
  expect(container).not.toHaveTextContent("private-id");
});

it("removes the disclosed claims and raw credential from an open tab at link expiry", () => {
  vi.useFakeTimers();
  const expiresAt = new Date(Date.now() + 5000).toISOString();
  render(
    <ShareExpiry expiresAt={expiresAt} unavailable={<p>Expired</p>}>
      <p>Visible name</p>
      <code>Credential</code>
    </ShareExpiry>,
  );
  act(() => vi.advanceTimersByTime(4999));
  expect(screen.getByText("Visible name")).toBeVisible();
  act(() => vi.advanceTimersByTime(1));
  expect(screen.queryByText("Visible name")).toBeNull();
  expect(screen.queryByText("Credential")).toBeNull();
  expect(screen.getByText("Expired")).toBeVisible();
});

it("rechecks long-lived links when a browser restores the page", () => {
  vi.useFakeTimers();
  const future = Date.now() + 365 * 86400000;
  render(
    <ShareExpiry expiresAt={new Date(future).toISOString()} unavailable="Expired">
      Disclosure
    </ShareExpiry>,
  );
  act(() => vi.advanceTimersByTime(100));
  expect(screen.getByText("Disclosure")).toBeVisible();
  vi.setSystemTime(future + 1);
  act(() => {
    window.dispatchEvent(new Event("pageshow"));
  });
  expect(screen.queryByText("Disclosure")).toBeNull();
});
