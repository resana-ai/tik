import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { usePathname } from "@/i18n/navigation";
import { CopilotTasks } from "./copilot-tasks";

vi.mock("@/i18n/navigation", () => ({ usePathname: vi.fn() }));
const context = { org: "org_active", url: "https://core.example/copilot" };

it.each([
  ["/packages", "en", "tik_packages"],
  ["/requests/new", "fa", "offer_checks"],
] as const)("prepares three read-only options from %s", (path, locale, playbook) => {
  vi.mocked(usePathname).mockReturnValue(path);
  render(<CopilotTasks context={context} locale={locale} />);
  const links = screen.getAllByRole("link");
  expect(links).toHaveLength(3);
  for (const [i, guidance] of ["actions", "risks", "handover"].entries()) {
    const link = links[i]!;
    expect(link).toHaveAttribute(
      "href",
      context.url + "?org=org_active&lang=" + locale + "&playbook=" + playbook + "&guidance=" + guidance,
    );
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  }
});

it("hides unavailable, unrecognized and private record contexts", () => {
  vi.mocked(usePathname).mockReturnValue("/packages");
  const { rerender, container } = render(<CopilotTasks context={null} locale="fa" />);
  expect(container).toBeEmptyDOMElement();
  vi.mocked(usePathname).mockReturnValue("/packages/person-1" as ReturnType<typeof usePathname>);
  rerender(<CopilotTasks context={context} locale="en" />);
  expect(container).toBeEmptyDOMElement();
});
