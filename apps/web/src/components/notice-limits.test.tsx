import { fireEvent, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { NoticeResponse, DisputeForm } from "@/app/[locale]/(app)/me/requests/[id]/forms";
import { NoticeForm } from "@/app/[locale]/(app)/requests/[id]/notice-form";
import { renderUI } from "@/test/intl";

vi.mock("@/app/[locale]/(app)/me/actions", () => ({ respondNotice: vi.fn(), openDispute: vi.fn() }));
vi.mock("@/app/[locale]/(app)/requests/actions", () => ({ sendNotice: vi.fn() }));

afterEach(() => {
  vi.unstubAllGlobals();
});

const checks = [{ id: "one", label: "Reference" }];

it.each([
  { control: <NoticeForm requestId="request" checks={checks} />, name: "message", min: null, max: 1000 },
  { control: <NoticeResponse noticeId="notice" />, name: "response", min: "3", max: 3000 },
  { control: <DisputeForm checks={checks} />, name: "reason", min: "10", max: 2000 },
])("keeps the original $name when the proposal exceeds its API limit", async ({ control, name, min, max }) => {
  const proposal = "ب".repeat(max + 1);
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ status: "ok", proposal })),
  );
  const { container } = renderUI(control, "fa");
  const input = container.querySelector<HTMLTextAreaElement>(`textarea[name="${name}"]`)!;
  expect(input.getAttribute("minlength")).toBe(min);
  expect(input.maxLength).toBe(max);
  const original = "متن من نباید از بین برود";
  fireEvent.change(input, { target: { value: original } });
  fireEvent.click(screen.getByRole("button", { name: "بهتر کردن با هوش مصنوعی" }));
  fireEvent.click(screen.getByRole("button", { name: "روشن‌تر" }));
  fireEvent.click(await screen.findByRole("button", { name: "همین متن خوب است" }));
  expect(input.value).toBe(original);
  expect(screen.getByText(/پیشنهاد از حد مجاز/)).toBeVisible();
});
