"use client";

import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { Search } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useLayoutEffect, useRef, useState, useTransition } from "react";
import { usePathname, useRouter } from "@/i18n/navigation";

export interface FilterSelect {
  name: string;
  label: string;
  options: { value: string; label: string }[];
}

/**
 * Search box + selects bound to the URL (`?q=…&status=…`), so filters survive reloads, can be
 * shared as links, and the server component re-renders the list. Changing a filter drops the cursor.
 */
export function FilterBar({ search, selects = [] }: { search?: string; selects?: FilterSelect[] }) {
  const t = useTranslations("common");
  const params = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const [pending, start] = useTransition();
  const source = params.toString();
  const [edit, setEdit] = useState<{ source: string; text: string; sent: string[] } | null>(null);
  const timer = useRef<number | undefined>(undefined);

  // A completed replace may belong to an earlier keystroke. Only an unrelated
  // URL (including a changed cursor) should discard more recent input.
  if (edit && edit.source !== source) {
    const index = edit.sent.lastIndexOf(source);
    setEdit(index < 0 ? null : { source, text: edit.text, sent: edit.sent.slice(index + 1) });
  }
  const target = pending ? edit?.sent.at(-1) : undefined;
  const filters = target === undefined ? params : new URLSearchParams(target);
  const q = edit?.text ?? params.get("q") ?? "";

  useLayoutEffect(() => {
    if (!edit) window.clearTimeout(timer.current);
  }, [edit]);

  useLayoutEffect(() => {
    const restore = () => {
      window.clearTimeout(timer.current);
      setEdit(null);
    };
    window.addEventListener("popstate", restore);
    return () => {
      window.removeEventListener("popstate", restore);
      // Activity keeps state when leaving the directory, even on a same-URL return.
      restore();
    };
  }, []);

  function push(changes: Record<string, string>) {
    window.clearTimeout(timer.current);
    const next = new URLSearchParams(filters.toString());
    if (search !== undefined && !("q" in changes)) changes.q = q;
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    next.delete("cursor");
    const query = next.toString();
    setEdit((previous) => ({
      source: previous?.source ?? source,
      text: next.get("q") ?? "",
      sent: [...(previous?.sent ?? []), query],
    }));
    start(() => router.replace(`${pathname}${query ? `?${query}` : ""}` as never, { scroll: false }));
  }

  // Only user input schedules a search. Resuming an effect must never rewrite history.
  function typeSearch(text: string) {
    window.clearTimeout(timer.current);
    setEdit({ source, text, sent: edit?.sent ?? [] });
    if (text !== (filters.get("q") ?? "")) {
      timer.current = window.setTimeout(() => push({ q: text }), 350);
    }
  }

  return (
    <div role="search" aria-busy={pending} className="mb-4 flex flex-wrap items-center gap-2">
      {search !== undefined ? (
        <div className="relative min-w-56 flex-1">
          <Search
            aria-hidden
            className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted"
          />
          <Input
            type="search"
            value={q}
            onChange={(event) => typeSearch(event.target.value)}
            placeholder={search}
            aria-label={search || t("search")}
            className="ps-9"
          />
        </div>
      ) : null}
      {selects.map((select) => (
        <NativeSelect
          key={select.name}
          aria-label={select.label}
          value={filters.get(select.name) ?? ""}
          onChange={(event) => push({ [select.name]: event.target.value })}
          className="min-w-40"
        >
          <option value="">{select.label}</option>
          {select.options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </NativeSelect>
      ))}
    </div>
  );
}
