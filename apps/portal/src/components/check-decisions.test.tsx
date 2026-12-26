import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { confirmConsent, sendConsentCode } from "@/app/[locale]/c/actions";
import { call } from "@/lib/api";
import { decisionScope } from "@/lib/decision";
import { readFlow } from "@/lib/flow";
import { CheckDecisions } from "./check-decisions";

vi.mock("@/lib/api", () => ({ call: vi.fn() }));
vi.mock("next-intl/server", () => ({ getLocale: async () => "en" }));
vi.mock("@/i18n/navigation", () => ({
  redirect: ({ href }: { href: string }) => {
    throw new Error(href);
  },
}));
const jar = new Map<string, string>();
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => ({ value: jar.get(name) }),
    set: (name: string, value: string) => void jar.set(name, value),
  }),
}));

const checks = [
  { id: "a", label: "Identity", body: "ID terms" },
  { id: "b", label: "Degree", body: "Degree terms" },
  { id: "c", label: "References", body: "Reference terms" },
];
const labels = { later: "Later", agree: "Allow", decline: "Decline" };
const token = "invitation_test";
beforeEach(() => {
  jar.clear();
  vi.clearAllMocks();
});

it("defaults every check to later and previews only explicitly authorized terms", async () => {
  const user = userEvent.setup();
  const { rerender } = render(
    <form aria-label="Decide">
      <CheckDecisions checks={checks} labels={labels} />
    </form>,
  );
  const form = screen.getByRole<HTMLFormElement>("form");
  expect(decisionScope(new FormData(form))).toEqual({ check_ids: [], decline_check_ids: [] });
  await user.click(within(screen.getByRole("group", { name: "Identity" })).getByLabelText("Allow"));
  await user.click(within(screen.getByRole("group", { name: "Degree" })).getByLabelText("Decline"));
  const scope = decisionScope(new FormData(form));
  expect(scope).toEqual({ check_ids: ["a"], decline_check_ids: ["b"] });
  rerender(<CheckDecisions checks={checks} labels={labels} confirmed={scope} />);
  expect(screen.getByText("ID terms")).toBeVisible();
  expect(screen.queryByText("Degree terms")).not.toBeInTheDocument();
  expect(screen.getByText("Degree").parentElement).toHaveTextContent("Decline");
  expect(screen.getByText("References").parentElement).toHaveTextContent("Later");
});

it("does not request a code for a fully deferred decision", async () => {
  const data = new FormData();
  data.set("token", token);
  data.set("decision.a", "later");
  await expect(sendConsentCode(data)).rejects.toThrow("nothing-chosen");
  expect(call).not.toHaveBeenCalled();
});

it.each([true, false])(
  "binds selections in the signed flow and ignores changed fields on confirmation (grant %s)",
  async (grant) => {
    const data = new FormData();
    data.set("token", token);
    data.set("decision.a", grant ? "agree" : "later");
    data.set("decision.b", "decline");
    const api = vi.mocked(call);
    api.mockResolvedValueOnce({ ok: true, status: 201, data: { challenge_id: "otp_1" } });
    await expect(sendConsentCode(data)).rejects.toThrow("step=code");
    const scope = { check_ids: grant ? ["a"] : [], decline_check_ids: ["b"] };
    expect(api).toHaveBeenCalledWith("POST", "/v1/step-up/challenges", {
      body: { purpose: "consent", invite_token: token, lang: "en", ...scope },
    });
    expect((await readFlow("consent", token))?.data).toEqual({ ...scope, lang: "en" });
    api.mockResolvedValueOnce({ ok: true, status: 200, data: { step_up_token: "proof" } });
    api.mockResolvedValueOnce({ ok: true, status: grant ? 201 : 200 });
    data.set("decision.b", "agree");
    data.set("code", "123456");
    await expect(confirmConsent(data)).rejects.toThrow(grant ? "done=consent" : "done=declineSelected");
    expect(api).toHaveBeenLastCalledWith(
      "POST",
      grant ? "/v1/consents" : "/v1/consents/declines",
      expect.objectContaining({
        stepUp: "proof",
        body: { invite_token: token, decline_check_ids: ["b"], ...(grant ? { check_ids: ["a"], lang: "en" } : {}) },
      }),
    );
    expect(await readFlow("consent", token)).toBeNull();
    expect((await readFlow("receipt", token))?.data?.done).toBe(grant ? "consent" : "declineSelected");
  },
);
