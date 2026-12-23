import { Input } from "@resana/ui/input";
import { Bookmark, Pin, PinOff } from "lucide-react";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { call } from "@/lib/api/raw";
import type { components } from "@/lib/api/schema";
import { env } from "@/lib/env";
import { requestFilters, requestViewHref } from "@/lib/request-views";
import { pinRequestView, unpinRequestView } from "./actions";
import { ShareFilters } from "./share-filters";

export async function RequestViews({ locale, filters }: { locale: string; filters: Record<string, unknown> }) {
  const fa = locale === "fa";
  const result = await call<components["schemas"]["RequestViews"]>("GET", "/v1/me/request-views");
  if (result.response.status === 403) return null;
  if (!result.data)
    return (
      <p role="status" className="text-sm text-muted">
        {fa
          ? "نمای ذخیره‌شده در دسترس نیست. می‌توانید همچنان از فیلترها استفاده کنید."
          : "Pinned views are unavailable. You can still filter this list."}
      </p>
    );
  const current = requestViewHref(locale, filters, "private");
  const share = new URL(requestViewHref(locale, filters, "share"), env().APP_URL).href;
  const title = fa ? "نماهای من" : "My views";
  const name = fa ? "نام نمای خصوصی" : "Private view name";
  return (
    <section aria-label={title} className="my-3 min-w-0 space-y-2">
      {result.data.items.length > 0 ? (
        <ul className="flex flex-wrap items-center gap-2" aria-label={title}>
          {result.data.items.map((view) => {
            const path = requestViewHref(locale, view.filters, "private");
            const remove = fa ? "برداشتن سنجاق" : "Unpin";
            return (
              <li
                key={view.id}
                className="flex max-w-full min-w-0 items-center gap-1 rounded-xl border border-line has-[a[aria-current]]:border-fg"
              >
                <a
                  href={path}
                  aria-current={current === path ? "page" : undefined}
                  className="flex min-h-11 min-w-0 items-center gap-2 rounded-lg ps-3 text-sm font-medium hover:underline"
                >
                  <Bookmark aria-hidden className="size-4 shrink-0" />
                  <bdi className="wrap-anywhere">{view.name}</bdi>
                </a>
                <ActionButton
                  size="icon"
                  variant="ghost"
                  className="size-11 shrink-0"
                  aria-label={remove + " " + view.name}
                  fields={{ view_id: view.id }}
                  action={unpinRequestView}
                  confirm={{
                    title: fa ? "این نما برداشته شود؟" : "Unpin this view?",
                    description: <bdi className="wrap-anywhere">{view.name}</bdi>,
                    label: remove,
                  }}
                >
                  <PinOff aria-hidden />
                </ActionButton>
              </li>
            );
          })}
        </ul>
      ) : null}
      <details className="rounded-xl border border-line px-4">
        <summary className="cursor-pointer py-3 text-sm font-medium">
          {fa ? "ذخیره یا اشتراک‌گذاری فیلترها" : "Save or share these filters"}
        </summary>
        <div className="grid min-w-0 gap-5 border-t border-line py-4 md:grid-cols-2">
          <ActionForm
            action={pinRequestView}
            className="min-w-0 space-y-2"
            success={fa ? "نما ذخیره شد" : "View pinned"}
            reset
          >
            {Object.entries(requestFilters(filters, "private")).map(([key, value]) => (
              <input key={key} type="hidden" name={key} value={value} />
            ))}
            <label className="grid gap-2 text-sm">
              {name}
              <Input name="name" required maxLength={60} autoComplete="off" pattern={".*\\S.*"} dir="auto" />
            </label>
            <p className="text-xs leading-6 text-muted">
              {fa
                ? "جست‌وجو و فیلترها فقط برای شما در این سازمان ذخیره می‌شوند. هر بار فهرست تازه باز می‌شود."
                : "Your search and filters stay private to your account in this organisation. Each visit loads current results."}
            </p>
            <SubmitButton size="sm" className="min-h-11">
              <Pin aria-hidden /> {fa ? "سنجاق کردن نما" : "Pin this view"}
            </SubmitButton>
          </ActionForm>
          <div className="min-w-0 space-y-2">
            <p className="text-sm leading-6">
              {fa
                ? "پیوند فقط فیلترها و ترتیب را دارد. نام نما، متن جست‌وجو و افراد انتخاب‌شده منتقل نمی‌شوند. هر کس فقط درخواست‌های مجاز خودش را می‌بیند."
                : "The link includes only filters and sort order. It leaves out the name, search text and selected people. Each recipient sees only requests they can access."}
            </p>
            <ShareFilters key={share} href={share} fa={fa} />
          </div>
        </div>
      </details>
    </section>
  );
}
