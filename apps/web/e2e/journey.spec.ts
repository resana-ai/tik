import { expect, test } from "@playwright/test";
import { expectAccessible } from "./axe";
import { linkTo, PORTAL, sentCount, signIn, typeCode, WEB } from "./support";

// The whole story of a pre-hire check, with the people in it: the recruiter orders, the candidate decides in the
// portal, the check runs, the recruiter reads the report. One serial run in one browser (desktop, Persian).
test.describe.serial("a pre-hire identity check, from request to report", () => {
  let invite = "";
  let requestPath = "";

  test("the recruiter orders the identity package for a candidate", async ({ page }) => {
    const before = await sentCount();
    await signIn(page, "نگار", WEB, "/requests/new");
    await page.getByLabel("نام و نام خانوادگی").fill("لیلا رضایی");
    await page.getByLabel("شماره‌ی موبایل").fill("09121234567");
    await page.getByLabel("شماره‌ی پیگیری شما").fill("kadr:cand_e2e_1");
    await page.getByRole("radio", { name: /^هویت$/ }).check();
    await page.getByRole("button", { name: "ارسال دعوت‌نامه" }).click();
    await page.waitForURL(/\/requests\/vrq_/);
    requestPath = new URL(page.url()).pathname;
    await expect(page.getByText("منتظر رضایت", { exact: true }).first()).toBeVisible();
    invite = await linkTo("/c/", before);
    expect(invite).toMatch(/^\/c\/[A-Za-z0-9_-]{20,}$/);
  });

  test("the candidate reads the consent, signs in and agrees with a code", async ({ page }) => {
    await page.goto(`${PORTAL}${invite}`);
    await expect(page.getByRole("heading", { name: "دیجی‌نو" })).toBeVisible();
    await expect(page.locator("footer bdi")).toHaveText(process.env.OFFICIAL_DOMAIN ?? new URL(PORTAL).host);
    await expectAccessible(page, "the portal consent page");
    await page.getByRole("link", { name: "ورود با رسانا" }).click();
    await page.getByRole("button", { name: /لیلا/ }).click();
    await page.waitForURL(`${PORTAL}${invite}`);
    await expect(page.getByRole("radio", { name: "بعداً تصمیم می‌گیرم" })).toBeChecked();
    await page.getByRole("radio", { name: "اجازه می‌دهم" }).check();
    await page.getByRole("button", { name: "ارسال کد تأیید" }).click();
    await expect(page.getByText(/کد را فرستادیم/)).toBeVisible();
    await typeCode(page);
    await expect(page.getByText("اجازه می‌دهم", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "تأیید انتخاب‌ها" }).click();
    await expect(page.getByText(/رضایت شما ثبت شد/)).toBeVisible();
    await page.getByRole("link", { name: "وارد کردن اطلاعات" }).click();
    await expectAccessible(page, "the portal identity form");
    await page.getByLabel("کد ملی").fill("0499370899");
    await page.getByRole("button", { name: "ارسال" }).click();
    await expect(page.getByText("کدی را که فرستادیم وارد کنید.")).toBeVisible();
    await typeCode(page);
    await page.getByRole("button", { name: "تأیید" }).click();
    await expect(page.getByText("دریافت شد")).toBeVisible();
  });

  test("the recruiter sees the result with its source and level, and no national code", async ({ page }) => {
    await signIn(page, "نگار", WEB, requestPath);
    await expect(page.getByText(/تأیید شد|گزارش آماده است|تحویل شد/).first()).toBeVisible({ timeout: 60_000 });
    await page.getByRole("link", { name: "باز کردن گزارش" }).click();
    await expect(page.getByText("داده‌ی آزمایشی").first()).toBeVisible();
    const body = await page.locator("body").innerText();
    expect(body).not.toContain("0499370899");
    expect(body).not.toMatch(/تاریخ تولد:/);
  });
});
