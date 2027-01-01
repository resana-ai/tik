import { beforeEach, expect, it, vi } from "vitest";
import { submitCheck } from "@/app/[locale]/c/actions";
import { call } from "@/lib/api";

vi.mock("@/lib/api", () => ({ call: vi.fn(), slug: () => "validation-error" }));
vi.mock("next-intl/server", () => ({ getLocale: async () => "fa" }));
vi.mock("@/i18n/navigation", () => ({
  redirect: ({ href }: { href: string }) => {
    throw new Error(href);
  },
}));

function employment(from: string, to: string) {
  const data = new FormData();
  data.set("token", "invitation_test");
  data.set("check_id", "chk_job");
  data.set("type", "employment");
  data.set("method", "employer_confirmation");
  data.set("employer", "شرکت ۱۲");
  data.set("title", "Designer");
  data.set("hr_contact", "hr@studio.example.test");
  data.set("from_year", from);
  data.set("from_month", "3");
  data.set("to_year", to);
  data.set("to_month", "11");
  return data;
}

beforeEach(() => {
  vi.clearAllMocks();
});

it.each([
  ["۱۴۰۱", "۱۴۰۳"],
  ["١٤٠١", "١٤٠٣"],
  ["1۴0١", "۱۴٠3"],
  ["1401", "1403"],
])("submits the same Jalali interval for %s to %s without changing names", async (from, to) => {
  vi.mocked(call).mockResolvedValueOnce({ ok: true, status: 200, data: { next: "manual_review" } });
  await expect(submitCheck(employment(from, to))).rejects.toThrow("done=manual_review");
  expect(call).toHaveBeenCalledTimes(1);
  expect(call).toHaveBeenCalledWith(
    "POST",
    "/v1/checks/chk_job/inputs",
    expect.objectContaining({
      body: {
        employment: expect.objectContaining({ employer: "شرکت ۱۲", period_from: "1401-03", period_to: "1403-11" }),
      },
    }),
  );
});

it("keeps the current job open-ended even if an end date was typed earlier", async () => {
  const form = employment("۱۴۰۱", "۱۴۰۳");
  form.set("current", "on");
  vi.mocked(call).mockResolvedValueOnce({ ok: true, status: 200, data: { next: "manual_review" } });
  await expect(submitCheck(form)).rejects.toThrow("done=manual_review");
  expect(vi.mocked(call).mock.calls[0]?.[2]?.body).toEqual({
    employment: expect.objectContaining({ current: true, period_from: "1401-03", period_to: undefined }),
  });
});

it("does not strip non-digits into a different year when the server rejects it", async () => {
  vi.mocked(call).mockResolvedValueOnce({ ok: false, status: 422 });
  await expect(submitCheck(employment("۱۴/۱", "۱۴۰۲"))).rejects.toThrow("error=validation-error");
  expect(vi.mocked(call).mock.calls[0]?.[2]?.body).toEqual({
    employment: expect.objectContaining({ period_from: "14/1-03" }),
  });
});
