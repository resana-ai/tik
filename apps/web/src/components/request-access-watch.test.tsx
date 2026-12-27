import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { RequestAccessWatch } from "./request-access-watch";

function show(fa = false) {
  vi.stubGlobal("BroadcastChannel", undefined);
  render(
    <RequestAccessWatch expected="current" area="requests" fa={fa}>
      <input defaultValue="Candidate only" />
    </RequestAccessWatch>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("does not restore a previously rendered tab after losing the organisation", async () => {
  const result = vi.fn().mockResolvedValue({ ok: false, status: 403 });
  vi.stubGlobal("fetch", result);
  show();
  act(() => {
    window.dispatchEvent(new Event("pagehide"));
  });
  expect(screen.getByDisplayValue("Candidate only")).not.toBeVisible();
  act(() => {
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
  });
  expect(await screen.findByText("Your access has changed")).toBeVisible();
  expect(screen.queryByDisplayValue("Candidate only")).toBeNull();
  expect(screen.getByRole("link")).toHaveAttribute("href", "/en/wallet");
  expect(result).toHaveBeenCalledWith(
    "/api/request-access?area=requests",
    expect.objectContaining({ cache: "no-store" }),
  );
});

it("discards an older success when a second check observes a different actor", async () => {
  let pending!: (value: unknown) => void;
  const first = new Promise((resolve) => {
    pending = resolve;
  });
  const fetcher = vi
    .fn()
    .mockReturnValueOnce(first)
    .mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ stamp: "replacement" }),
    });
  vi.stubGlobal("fetch", fetcher);
  show(true);
  act(() => {
    window.dispatchEvent(new Event("focus"));
    window.dispatchEvent(new Event("tik:permissions"));
  });
  expect(await screen.findByText("دسترسی شما تغییر کرده است")).toBeVisible();
  await act(async () => {
    pending({ ok: true, status: 200, json: async () => ({ stamp: "current" }) });
  });
  expect(screen.queryByDisplayValue("Candidate only")).toBeNull();
  expect(screen.getByRole("link")).toHaveAttribute("href", "/wallet");
});

it("preserves work across a successful check and blocks an outage", async () => {
  const request = vi
    .fn()
    .mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ stamp: "current" }),
    })
    .mockRejectedValueOnce(new Error("Offline"));
  vi.stubGlobal("fetch", request);
  show();
  const input = screen.getByDisplayValue("Candidate only");
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await waitFor(() => expect(input).toBeVisible());
  act(() => {
    window.dispatchEvent(new Event("focus"));
  });
  expect(await screen.findByText("Access could not be verified")).toBeVisible();
  expect(screen.queryByDisplayValue("Candidate only")).toBeNull();
  expect(screen.getByRole("button", { name: "Check again" })).toBeEnabled();
});
