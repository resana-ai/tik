import { render, screen } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { CodeForm } from "./code-form";

let locale: "en" | "fa" = "en";
vi.mock("next-intl/server", () => ({
  getLocale: async () => locale,
  getTranslations: async () => (key: keyof typeof en.code) => (locale === "en" ? en : fa).code[key],
}));

async function form(lang: "en" | "fa", cancelHref?: string) {
  locale = lang;
  return CodeForm({ action: vi.fn(), hidden: { token: "sample" }, label: "Confirm", cancelHref });
}

it.each(["/c/sample", "/c/sample/checks/chk_work?correction=1", "/e/sample", "/r/sample"])(
  "renders a usable Back link in the current language for %s even before hydration",
  async (path) => {
    for (const lang of ["en", "fa"] as const) {
      const host = document.createElement("div");
      host.innerHTML = renderToStaticMarkup(await form(lang, path));
      const link = host.querySelector("a");
      expect(link).toHaveTextContent(lang === "en" ? en.code.back : fa.code.back);
      expect(link).toHaveAttribute("href", (lang === "en" ? "/en" : "") + path);
    }
  },
);

it.each(["/en/c/sample", "https://example.test/c/sample", "//example.test/c/sample"])(
  "leaves an existing destination %s intact",
  async (path) => {
    render(await form("en", path));
    expect(screen.getByRole("link", { name: en.code.back })).toHaveAttribute("href", path);
  },
);

it("omits Back when the code step has no return link", async () => {
  render(await form("fa"));
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.getByRole("textbox", { name: fa.code.label })).toBeRequired();
});
