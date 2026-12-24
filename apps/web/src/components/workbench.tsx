"use client";
import { FileUp, ShieldCheck, Trash2, Download } from "lucide-react";
import { useRef, useState } from "react";
import type { VerifyResult } from "@/app/[locale]/(public)/verify/actions";

export function receipt(result: VerifyResult, checkedAt: string) {
  return JSON.stringify(
    {
      checked_at: checkedAt,
      verified: result.ok === true,
      environment: result.environment,
      issuer: result.issuer?.did,
      trusted: result.issuer?.trusted,
      signature_valid: result.signature?.valid,
      expiry_valid: result.expiry?.valid,
      status: result.status,
    },
    null,
    2,
  );
}

export function CredentialImport({
  fa,
  onChange,
  busy,
  filled,
}: {
  fa: boolean;
  onChange: (value: string) => void;
  busy: boolean;
  filled: boolean;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const [reading, setReading] = useState(false);
  const [warning, setWarning] = useState("");
  const [name, setName] = useState("");
  async function read(file?: File) {
    if (!file || busy || reading) return;
    setReading(true);
    setWarning("");
    setName("");
    onChange("");
    try {
      if (file.size > 240000) throw new Error();
      const raw = (await file.text()).trim();
      if (!raw || raw.length > 60000 || raw.includes("\u0000")) throw new Error();
      if (raw.startsWith("{")) JSON.parse(raw);
      else if (!raw.startsWith("ey") || !raw.includes(".")) throw new Error();
      onChange(raw);
      setName(file.name);
    } catch {
      setWarning(
        fa
          ? "فایل معتبر JSON یا SD-JWT تا ۶۰ هزار کاراکتر انتخاب کنید."
          : "Choose a valid JSON or SD-JWT file under 60,000 characters.",
      );
    } finally {
      setReading(false);
    }
  }
  return (
    <section
      className="workbench"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        void read(e.dataTransfer.files[0]);
      }}
    >
      <header>
        <ShieldCheck aria-hidden />
        <div>
          <h2>{fa ? "بررسی فایل مدرک" : "Check a credential file"}</h2>
          <p>
            {fa
              ? "فایل را اینجا بکشید. مدرک فقط پس از زدن دکمهٔ بررسی به سرور فرستاده می‌شود."
              : "Drop a file here. It stays in this tab until you request verification."}
          </p>
        </div>
      </header>
      <div className="wb-row">
        <input
          type="file"
          hidden
          ref={ref}
          accept=".json,.jwt,.sd-jwt,.txt,application/json"
          onChange={(e) => {
            void read(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <button type="button" disabled={busy || reading} onClick={() => ref.current?.click()}>
          <FileUp aria-hidden />
          {fa ? "انتخاب فایل" : "Choose file"}
        </button>
        {filled ? (
          <button
            type="button"
            disabled={busy || reading}
            onClick={() => {
              onChange("");
              setName("");
              setWarning("");
            }}
          >
            <Trash2 aria-hidden />
            {fa ? "پاک کردن" : "Clear"}
          </button>
        ) : null}
        <span className="truncate" role="status" dir="auto">
          {filled ? name : warning}
        </span>
      </div>
    </section>
  );
}

export function DownloadReceipt({ result, checkedAt, fa }: { result: VerifyResult; checkedAt: string; fa: boolean }) {
  return (
    <a
      className="inline-flex items-center gap-2 text-sm text-product-fg underline"
      download="tik-check.json"
      href={"data:application/json;charset=utf-8," + encodeURIComponent(receipt(result, checkedAt))}
    >
      <Download aria-hidden className="size-4" />
      {fa ? "دریافت خلاصه بدون داده‌های شخصی مدرک" : "Download check summary without disclosed claims"}
    </a>
  );
}
