import "server-only";
import {
  AiDraftFor,
  AiExplain,
  AiInsight,
  type AiInsightProps,
  AiSort,
  type AiItem,
  type AiLabelOption,
} from "@resana/ui/ai";
import type { ComponentProps, ReactNode } from "react";
import { PRODUCT } from "@/lib/constants";
import { copilotUrl } from "@/lib/copilot";

type Lang = "fa" | "en";
const LIMIT = 12_000;

function lang(locale: string): Lang {
  return locale === "fa" ? "fa" : "en";
}

/** What a page hands to AI must fit the request: long lists lose their tail, never their head. */
export function fit(context: Record<string, unknown>): Record<string, unknown> {
  let size = JSON.stringify(context).length;
  if (size <= LIMIT) return context;
  const out: Record<string, unknown> = { ...context };
  const lists = Object.entries(out)
    .filter((entry): entry is [string, unknown[]] => Array.isArray(entry[1]))
    .sort((a, b) => JSON.stringify(b[1]).length - JSON.stringify(a[1]).length);
  for (const [key, list] of lists) {
    let kept = list;
    while (kept.length > 3 && size > LIMIT) {
      kept = kept.slice(0, Math.ceil(kept.length / 2));
      out[key] = kept;
      size = JSON.stringify(out).length;
    }
    if (size <= LIMIT) break;
  }
  return size <= LIMIT ? out : { note: "too much to read at once" };
}

type Shared = Omit<AiInsightProps, "product" | "locale" | "context" | "endpoint"> & {
  locale: string;
  context: Record<string, unknown>;
};

/** An AI read of what the page shows. On an install without the stack it renders nothing. */
export function PageInsight({ locale, context, ...props }: Shared) {
  if (!copilotUrl()) return null;
  return <AiInsight {...props} product={PRODUCT} locale={lang(locale)} context={fit(context)} />;
}

/** "Explain this" for a chart or a table, answered from its own numbers. */
export function PageExplain({ locale, context, ...props }: Omit<Shared, "task" | "labels" | "variant" | "heading">) {
  if (!copilotUrl()) return null;
  return <AiExplain {...props} product={PRODUCT} locale={lang(locale)} context={fit(context)} />;
}

/** Sorts a list with the AI classifier; `AiTag` inside shows each row's label. */
export function PageSort({
  locale,
  surface,
  options,
  items,
  instruction,
  children,
}: {
  locale: string;
  surface: string;
  options: AiLabelOption[];
  items: AiItem[];
  instruction?: string;
  children: ReactNode;
}) {
  if (!copilotUrl() || items.length === 0) return <>{children}</>;
  return (
    <AiSort
      product={PRODUCT}
      surface={surface}
      locale={lang(locale)}
      options={options}
      items={items}
      {...(instruction ? { instruction } : {})}
    >
      {children}
    </AiSort>
  );
}

/** "Draft with AI" for one field of the form it sits in; it reads the form's other fields itself. */
export function PageDraft({
  locale,
  ...props
}: Omit<ComponentProps<typeof AiDraftFor>, "product" | "locale" | "endpoint"> & { locale: string }) {
  if (!copilotUrl()) return null;
  return <AiDraftFor {...props} product={PRODUCT} locale={lang(locale)} />;
}
