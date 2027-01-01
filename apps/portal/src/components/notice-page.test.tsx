import { render, screen } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { expect, it, vi } from "vitest";
import NoticePage from "@/app/[locale]/c/[token]/notices/[noticeId]/page";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { call } from "@/lib/api";

let locale: "en" | "fa" = "en";
vi.mock("next-intl/server", () => ({
  setRequestLocale: (lang: "en" | "fa") => {
    locale = lang;
  },
  getTranslations: async () => createTranslator({ locale, messages: locale === "en" ? en : fa, namespace: "notice" }),
}));
vi.mock("@/lib/env", () => ({ env: () => ({ WEB_URL: "https://workspace.example.test/" }) }));
vi.mock("@/lib/api", () => ({ hasSession: async () => true, call: vi.fn() }));
vi.mock("@/lib/nav", () => ({ signIn: vi.fn() }));
vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
vi.mock("@/components/problem", () => ({ ProblemAlert: () => null, codeParam: (code: string) => code }));
vi.mock("@/app/[locale]/c/actions", () => ({ answerNotice: vi.fn() }));

const token = "notice_link_only";
const noticeId = "ntc_1";
async function page(lang: "en" | "fa", status: string, responded: boolean, done?: string) {
  vi.mocked(call).mockResolvedValueOnce({
    ok: true,
    status: 200,
    data: { id: noticeId, request_id: "vrq_7", response_due_at: "2027-01-04T12:00:00Z", status, responded },
  });
  return NoticePage({
    params: Promise.resolve({ locale: lang, token, noticeId }),
    searchParams: Promise.resolve({ done }),
  });
}

it.each(["en", "fa"] as const)("returns from the %s notice to the matching candidate copy", async (lang) => {
  const t = (lang === "en" ? en : fa).notice;
  const { container } = render(await page(lang, "sent", false));
  expect(call).toHaveBeenLastCalledWith("GET", "/v1/candidate-notices/ntc_1");
  expect(screen.getByRole("textbox", { name: t.yourWords })).toBeRequired();
  expect(container.querySelector('input[name="notice_id"]')).toHaveValue(noticeId);
  const back = screen.getByRole("link", { name: t.back });
  const base = "https://workspace.example.test" + (lang === "en" ? "/en" : "");
  expect(back).toHaveAttribute("href", base + "/me/requests/vrq_7");
  expect(back).toHaveAttribute("referrerpolicy", "no-referrer");
  expect(back).toHaveAttribute("rel", "noreferrer");
});

it.each(["en", "fa"] as const)("shows a saved %s reply on reload without relying on a query", async (lang) => {
  const t = (lang === "en" ? en : fa).notice;
  const { rerender } = render(await page(lang, "sent", false, "sent"));
  expect(screen.queryByText(t.sent)).toBeNull();
  expect(screen.getByRole("button", { name: t.send })).toBeEnabled();
  rerender(await page(lang, "responded", true));
  expect(screen.getByText(t.sent)).toBeVisible();
  expect(screen.queryByText(t.closed)).toBeNull();
  expect(screen.queryByRole("textbox")).toBeNull();
  rerender(await page(lang, "expired", false, "sent"));
  expect(screen.getByText(t.closed)).toBeVisible();
  expect(screen.queryByText(t.sent)).toBeNull();
});
