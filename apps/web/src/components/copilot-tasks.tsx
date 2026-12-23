"use client";

import { ArrowUpRight, Sparkles } from "lucide-react";
import { usePathname } from "@/i18n/navigation";
import type { copilotContext } from "@/lib/copilot";
import { playbooks, reviewUrl } from "./copilot-review";

// Exact routes only. Never pass the path, search, form inputs or record IDs to Copilot.
const single: readonly string[] = ["/packages"];
const combined: readonly string[] = ["/requests/new"];
const modes = [
  ["actions", "Next steps", "گام‌های بعدی"],
  ["risks", "Check risks", "بررسی ریسک‌ها"],
  ["handover", "Team handover", "گزارش برای تیم"],
] as const;

type Context = ReturnType<typeof copilotContext>;

export function CopilotTasks({ context, locale }: { context: Context; locale: string }) {
  const path = usePathname();
  const cross = combined.includes(path);
  if (!context || (!cross && !single.includes(path))) return null;
  const plan = playbooks[cross ? 1 : 0];
  const lang = locale === "fa" ? "fa" : "en";
  const fa = lang === "fa";
  const title = cross
    ? fa
      ? "بررسی‌های پیش از پیشنهاد کار"
      : "Plan pre-offer checks"
    : fa
      ? "بررسی رضایت و زمان پاسخ"
      : "Check consent and turnaround";
  const boundary = cross
    ? fa
      ? "برای مقایسهٔ حقوق و بسته‌های بررسی سابقه، شغل را در رسانا وارد کنید. پیشنهادی ارسال نمی‌شود."
      : "Enter a role in Resana to compare market pay and check packages. No offer is sent."
    : fa
      ? "از فهرست بسته‌ها استفاده می‌شود. مدرکی پیوست و استعلامی ثبت نمی‌شود."
      : "Uses the package catalogue. No documents are attached or checks ordered.";
  return (
    <section className="copilot-tasks" aria-label={fa ? "دستیار رسانا" : "Resana assistant"}>
      <div className="task-heading">
        <strong>
          <Sparkles aria-hidden />
          {fa ? "دستیار رسانا" : "Resana assistant"}
        </strong>
        <span>{title}</span>
      </div>
      <div className="task-links">
        {modes.map(([guidance, en, farsi]) => {
          const url = new URL(reviewUrl(context, lang, plan));
          url.searchParams.set("guidance", guidance);
          const label = fa ? farsi : en;
          return (
            <a
              key={guidance}
              href={url.href}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={label + " · " + title + (fa ? " · در تب جدید" : " · opens in a new tab")}
            >
              {label}
              <ArrowUpRight aria-hidden />
            </a>
          );
        })}
      </div>
      <p>
        {boundary}{" "}
        {fa
          ? "فقط با تأیید شما در رسانا شروع می‌شود. برای تحلیل باید هوش مصنوعی روشن باشد."
          : "Starts only when you confirm in Resana. The analysis needs AI to be switched on."}
      </p>
    </section>
  );
}
