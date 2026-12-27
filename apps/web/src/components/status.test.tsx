import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderUI } from "@/test/intl";
import { Assurance, SandboxBadge, Status } from "./status";

describe("status badges", () => {
  it("names a status in the person's language and never in colour alone", () => {
    renderUI(<Status value="unable_to_verify" />);
    expect(screen.getByText("نتوانستیم تأیید کنیم")).toBeInTheDocument();
  });

  it("shows an unknown status as it is", () => {
    renderUI(<Status value="something_new" />);
    expect(screen.getByText("something_new")).toBeInTheDocument();
  });

  it("says how sure a result is", () => {
    renderUI(<Assurance value="document_reviewed" />, "en");
    expect(screen.getByText("Document reviewed")).toBeInTheDocument();
  });

  it("labels test data and shows nothing for a real result", () => {
    const { container } = renderUI(<SandboxBadge environment="production" />);
    expect(container).toBeEmptyDOMElement();
    renderUI(<SandboxBadge environment="sandbox" />);
    expect(screen.getByText("داده‌ی آزمایشی")).toBeInTheDocument();
  });
});
