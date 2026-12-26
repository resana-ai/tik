import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

/** WCAG 2.2 AA on the page as rendered: no violation of the A and AA rules. */
export async function expectAccessible(page: Page, label: string) {
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  const summary = result.violations.map(
    (v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s), first: ${v.nodes[0]?.target.join(" ")}`,
  );
  expect(summary, `accessibility of ${label}`).toEqual([]);
}
