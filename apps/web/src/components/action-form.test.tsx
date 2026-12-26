import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ActionForm, SubmitButton } from "./action-form";
import type { ActionResult } from "@/lib/action-result";

const toast = vi.fn();
vi.mock("@resana/ui/toast", () => ({ toast: (...args: unknown[]) => toast(...args), Toaster: () => null }));

describe("a form that posts to a server action", () => {
  it("keeps what the person typed when it is refused, and clears it after success", async () => {
    const action = vi
      .fn<(form: FormData) => Promise<ActionResult>>()
      .mockResolvedValueOnce({ ok: false, error: { status: 503, title: "در دسترس نیست" } })
      .mockResolvedValue({ ok: true });
    render(
      <ActionForm action={action}>
        <input aria-label="note" name="note" />
        <SubmitButton>ارسال</SubmitButton>
      </ActionForm>,
    );
    const note = screen.getByLabelText("note");
    await userEvent.type(note, "a long answer");
    await userEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(toast).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByRole("button")).toBeEnabled());
    expect(note).toHaveValue("a long answer");
    await userEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(note).toHaveValue(""));
    expect(action).toHaveBeenCalledTimes(2);
    const keys = action.mock.calls.map(([form]) => form.get("_idem"));
    expect(keys[1]).toBe(keys[0]); // the same try, not a second one
  });
});
