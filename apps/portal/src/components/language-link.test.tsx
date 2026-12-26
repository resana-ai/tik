import { UIProvider } from "@resana/ui/provider";
import { act, render, screen } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LanguageLink } from "./language-link";

vi.mock("@/i18n/navigation", () => ({
  usePathname: () => "/privacy",
  getPathname: ({ locale, href }: { locale: string; href: string }) => (locale === "en" ? "/en" : "") + href,
}));

afterEach(() => {
  document.cookie = "resana_theme=; max-age=0; path=/";
  document.documentElement.removeAttribute("data-theme");
  window.history.replaceState(null, "", "/");
});

describe("portal appearance and language", () => {
  it.each(["fa", "en"] as const)("waits for the full address before activating the %s link", (to) => {
    const locale = to === "fa" ? "en" : "fa";
    const from = (locale === "en" ? "/en" : "") + "/privacy";
    const target = (to === "en" ? "/en" : "") + "/privacy";
    const suffix = "?topic=1&topic=two%2Bthree#rights";
    window.history.replaceState(null, "", from + suffix);
    const ui = (
      <UIProvider locale={locale}>
        <LanguageLink to={to} label={to} />
      </UIProvider>
    );
    const host = document.createElement("div");
    host.innerHTML = renderToString(ui);
    expect(host.querySelector("[data-language-wait]")).toHaveAttribute("aria-disabled", "true");
    expect(host.querySelector("noscript")?.innerHTML).toContain(target);
    document.body.appendChild(host);
    render(ui, { container: host, hydrate: true });
    const link = screen.getByRole("link", { name: to });
    expect(link).toHaveAttribute("href", target + suffix);
    expect(link).toHaveAttribute("hreflang", to);
    expect(link).toHaveAttribute("lang", "en");
    expect(link).toHaveAttribute("referrerpolicy", "no-referrer");
    expect(host.querySelector("[data-language-wait]")).toBeNull();
  });

  it.each(["fa", "en"] as const)(
    "restores the current page in %s without dropping repeated values or the anchor",
    (to) => {
      const target = (to === "en" ? "/en" : "") + "/privacy?topic=1&topic=two%2Bthree";
      const locale = to === "en" ? "fa" : "en";
      window.history.replaceState(null, "", "/privacy?topic=1&topic=two%2Bthree#main");
      render(
        <UIProvider locale={locale}>
          <LanguageLink to={to} label={to} />
        </UIProvider>,
      );
      const link = screen.getByRole("link", { name: to });
      expect(link).toHaveAttribute("href", target + "#main");
      expect(link).toHaveAttribute("referrerpolicy", "no-referrer");
      act(() => {
        window.history.replaceState(null, "", "/privacy?topic=1&topic=two%2Bthree#rights");
        window.dispatchEvent(new Event("hashchange"));
      });
      expect(link).toHaveAttribute("href", target + "#rights");
      expect(document.documentElement.dataset.theme).toBe("dark");
    },
  );

  it("respects a saved light choice even when the root streamed in dark mode", () => {
    document.cookie = "resana_theme=light; path=/";
    document.documentElement.setAttribute("data-theme", "dark");
    render(
      <UIProvider locale="en">
        <LanguageLink to="fa" label="Persian" />
      </UIProvider>,
    );
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(screen.getByRole("button", { name: "Theme" })).toBeVisible();
  });
});
