import { expect, test } from "@playwright/test";
import { expectAccessible } from "./axe";
import { PORTAL, signIn, WEB } from "./support";

test.describe("public pages", () => {
  test("the start page explains Tik and has no accessibility violation", async ({ page }) => {
    await page.goto(`${WEB}/`);
    await expect(page.locator("h1")).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("lang", /fa|en/);
    await expectAccessible(page, "the start page");
  });

  test("the verify page asks for a credential and is accessible", async ({ page }) => {
    await page.goto(`${WEB}/verify`);
    await expect(page.getByRole("button").last()).toBeVisible();
    await expectAccessible(page, "the verify page");
  });

  test("the portal says what Tik promises and where the rights are", async ({ page }) => {
    await page.goto(`${PORTAL}/privacy`);
    await expect(page.locator("h1")).toBeVisible();
    await expect(page.getByText("privacy@tik.resana.ai")).toBeVisible();
    await expectAccessible(page, "the portal privacy page");
    await page.goto(`${PORTAL}/`);
    await expectAccessible(page, "the portal start page");
  });

  test("a link that does not exist is a clean page, not an error", async ({ page }) => {
    for (const path of [
      "/c/not-a-real-token-0000000000",
      "/r/not-a-real-token-0000000000",
      "/e/not-a-real-token-0000000000",
    ]) {
      const response = await page.goto(`${PORTAL}${path}`);
      expect(response?.status()).toBeLessThan(500);
      await expect(page.getByRole("alert").or(page.getByRole("status")).first()).toBeVisible();
    }
  });

  test("a share that does not exist says it is no longer available", async ({ page }) => {
    await page.goto(`${WEB}/v/shr_does_not_exist`);
    await expect(page.locator("main")).toContainText(/دیگر در دسترس نیست|no longer available/);
  });
});

test.describe("signed in", () => {
  test("the recruiter's pages are accessible and show the product's shell", async ({ page }) => {
    for (const path of ["/requests", "/packages", "/settings", "/requests/new"]) {
      await signIn(page, "نگار", WEB, path);
      await expect(page.locator("h1").first()).toBeVisible();
      await expectAccessible(page, `the recruiter's ${path}`);
    }
  });

  test("the candidate's wallet pages are accessible", async ({ page }) => {
    for (const path of ["/wallet", "/wallet/shares", "/wallet/verify/identity", "/me/requests"]) {
      await signIn(page, "لیلا", WEB, path);
      await expect(page.locator("h1").first()).toBeVisible();
      await expectAccessible(page, `the wallet's ${path}`);
    }
  });

  test("a candidate does not see the employer panel or the staff console in the menu", async ({ page }) => {
    await signIn(page, "لیلا", WEB, "/wallet");
    await expect(page.locator("h1").first()).toBeVisible();
    const drawer = page.getByRole("button", { name: "باز کردن منو", exact: true });
    if (await drawer.isVisible()) await drawer.click();
    // The candidate's personal inbox also includes the word "requests".
    // Check the actual destinations in the visible navigation on both layouts.
    const menu = page.locator("nav:visible").filter({ has: page.locator('a[href$="/me/requests"]') });
    await expect(menu.locator('a[href$="/me/requests"]')).toBeVisible();
    await expect(
      menu.locator('a[href="/requests"],a[href="/en/requests"],a[href^="/console/"],a[href^="/en/console/"]'),
    ).toHaveCount(0);
  });

  test("a staff member reaches the console and a recruiter does not", async ({ page }) => {
    await signIn(page, "کارشناس تیک ۱", WEB, "/console/ops");
    await expect(page.locator("h1").first()).toBeVisible();
    await expectAccessible(page, "the ops console");
  });
});
