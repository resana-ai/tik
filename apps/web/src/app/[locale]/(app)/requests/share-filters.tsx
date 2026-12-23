"use client";

import { Button } from "@resana/ui/button";
import { Check, Link2 } from "lucide-react";
import { useState } from "react";

export function ShareFilters({ href, fa }: { href: string; fa: boolean }) {
  const [result, setResult] = useState<"copied" | "manual" | null>(null);
  const label = fa ? "کپی پیوند فیلترها" : "Copy filter link";
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-2">
      <Button
        type="button"
        size="sm"
        variant="outline"
        className="min-h-11"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(href);
            setResult("copied");
          } catch {
            setResult("manual");
          }
        }}
      >
        {result === "copied" ? <Check aria-hidden /> : <Link2 aria-hidden />}
        <span aria-live="polite">{result === "copied" ? (fa ? "پیوند کپی شد" : "Link copied") : label}</span>
      </Button>
      {result === "manual" ? (
        <label className="grid min-w-0 flex-1 gap-1 text-sm">
          {fa ? "پیوند را انتخاب و کپی کنید" : "Select and copy this link"}
          <input
            dir="ltr"
            readOnly
            className="min-h-11 min-w-0 rounded-lg border border-line px-2"
            value={href}
            onFocus={(event) => event.currentTarget.select()}
          />
        </label>
      ) : null}
    </div>
  );
}
