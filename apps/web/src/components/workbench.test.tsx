import { useState } from "react";
import { expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { receipt, CredentialImport } from "./workbench";
import { vi } from "vitest";
it("reads locally and keeps disclosed values out of downloaded summaries", async () => {
  const change = vi.fn();
  function Form() {
    const [value, setValue] = useState("");
    return (
      <CredentialImport
        fa={false}
        onChange={(next) => {
          setValue(next);
          change(next);
        }}
        busy={false}
        filled={!!value}
      />
    );
  }
  const { container } = render(<Form />);
  const file = new File(['{"a":1}'], "test.json");
  Object.defineProperty(file, "text", { value: async () => '{"a":1}' });
  fireEvent.change(container.querySelector("input")!, { target: { files: [file] } });
  expect(await screen.findByText("test.json")).toBeTruthy();
  expect(change).toHaveBeenLastCalledWith('{"a":1}');
  expect(receipt({ ok: true, disclosed_claims: { phone: "sensitive" } }, "now")).not.toContain("sensitive");
});
