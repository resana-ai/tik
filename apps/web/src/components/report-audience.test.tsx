import { screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { MESSAGES, renderUI, translator } from "@/test/intl";
import type { Report } from "@/lib/types";
import { ReportView } from "./report-view";

let language: "fa" | "en" = "en";
vi.mock("next-intl/server", () => ({
  getLocale: async () => language,
  getTranslations: async (namespace: string) => translator(namespace, language),
}));
const at = "2026-12-01T15:05:00Z";
const shared = {
  report_id: "report",
  request_id: "request",
  version: 2,
  generated_at: at,
  final: true,
  reason: "initial",
  disputes_open: 1,
  candidate_notes: [{ text: "Candidate statement" }],
  subject: { source: "verified_identity", display_name_fa: "نمونه", display_name_en: "Sample" },
  watermark: { viewer: "Viewer A", at },
  sections: [
    {
      type: "degree",
      check_id: "check-a",
      status: "completed",
      result: "verified",
      claimed: { university: "Test university" },
      verified: { program: { name: "Subject" } },
      source: "Records",
      method: "review",
      assurance_level: "document_reviewed",
      environment: "sandbox",
      completed_at: at,
      explanation: { fa: "توضیح", en: "Details" },
      note: { en: "Notice", fa: "یادداشت" },
    },
    {
      type: "reference",
      check_id: "check-b",
      status: "completed",
      completed_count: 1,
      total_count: 2,
      method: "test",
      referees: [
        {
          id: "source-a",
          name: "Ref A",
          relationship: "manager",
          status: "submitted",
          company: "Sample Co",
          flags: ["fast_response", "custom"],
          answers: [
            { question_id: "a", kind: "text", question: "Prompt A", answer: "Private comment" },
            { question_id: "b", kind: "rating", question: "Prompt B", answer: { value: 3 } },
          ],
        },
        { id: "source-b", name: "Ref B", relationship: "peer", status: "invited", flags: [] },
      ],
    },
  ],
  summary: {
    id: "summary",
    version: 1,
    status: "ready",
    generated_by: "rules",
    points: [
      { text: "Summary point", citations: [{ referee_id: "source-a" }, { referee_id: "missing" }] },
      { text: "Second" },
    ],
  },
} satisfies Report;

it.each(["en", "fa"] as const)(
  "excludes all employer-only referee material in the %s candidate copy",
  async (locale) => {
    language = locale;
    const t = MESSAGES[locale].report;
    const { container } = renderUI(await ReportView({ audience: "candidate", report: shared }), locale);
    expect(screen.getByText(t.candidateCopy)).toBeVisible();
    expect(screen.getByText("Candidate statement")).toBeVisible();
    expect(screen.getByText(t.sandboxNote)).toBeVisible();
    expect(screen.getByText(t.notRecorded)).toBeVisible();
    expect(screen.getByText(locale === "fa" ? "توضیح" : "Details")).toBeVisible();
    for (const privateValue of [
      "Ref A",
      "Ref B",
      "Viewer A",
      "Private comment",
      "Prompt A",
      "Summary point",
      "source-a",
    ]) {
      expect(container.innerHTML).not.toContain(privateValue);
    }
    expect(screen.queryByRole("link")).toBeNull();
  },
);

it.each(["en", "fa"] as const)("links only available references in the %s employer report", async (locale) => {
  language = locale;
  const t = MESSAGES[locale].report;
  const { container } = renderUI(await ReportView({ audience: "employer", report: shared }), locale);
  expect(screen.getByText(t.summaryRules)).toBeVisible();
  expect(screen.getByText(t.citationUnavailable)).toBeVisible();
  const citation = screen.getByRole("link");
  expect(citation).toHaveAccessibleName(t.citation.replace("{name}", "Ref A"));
  expect(citation).toHaveAttribute("href", "#ref-source-a");
  expect(container.querySelector("#ref-source-a")).toHaveTextContent("Private comment");
  expect(container.querySelector("#ref-source-a")).toHaveAttribute("tabindex", "-1");
  expect(screen.getByText("Test university")).toBeVisible();
  expect(screen.getByText(/Viewer A/)).toBeVisible();
  expect(screen.getByText(t.disputeTitle)).toBeVisible();
  expect(screen.queryByText(t.candidateCopy)).toBeNull();
});

it("distinguishes a pending employer report without a watermark from a candidate copy", async () => {
  language = "en";
  const report: Report = {
    ...shared,
    final: false,
    subject: { source: "typed" },
    candidate_notes: [],
    disputes_open: 0,
    sections: [{ type: "reference", status: "queued", check_id: "new" }],
    summary: { id: null, version: 0, status: "not_ready", generated_by: "rules", points: [] },
  };
  delete report.watermark;
  renderUI(await ReportView({ audience: "employer", report }), "en");
  const t = MESSAGES.en.report;
  expect(screen.getByText(t.summaryNotReady)).toBeVisible();
  expect(screen.getByText(t.partial)).toBeVisible();
  expect(screen.getByText(t.nameTyped)).toBeVisible();
  expect(screen.queryByText(t.candidateCopy)).toBeNull();
  expect(screen.queryByRole("link")).toBeNull();
});
