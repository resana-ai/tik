import { ClipboardCheck, Wallet, ShieldCheck } from "lucide-react";

export function features(fa: boolean) {
  return [
    {
      href: "/requests/new",
      Icon: ClipboardCheck,
      device: "cardfile" as const,
      label: fa ? "درخواست بررسی" : "Request checks",
      instructions: fa
        ? "پس از ورود، سازمان و بستهٔ بررسی را انتخاب کنید. اطلاعات تماس متقاضی را وارد کنید و قبل از ارسال، موارد درخواستی را مرور کنید. آغاز بررسی به رضایت متقاضی بستگی دارد."
        : "Sign in, select an organisation and choose a check package. Enter the applicant contact and review the requested checks. The applicant must consent before a check begins.",
    },
    {
      href: "/wallet",
      Icon: Wallet,
      device: "certificate" as const,
      label: fa ? "کیف مدارک" : "Credential wallet",
      instructions: fa
        ? "مدرک صادرشده را باز کنید. فقط اطلاعات لازم را برای اشتراک انتخاب کنید و تاریخ انقضا را مشخص کنید. لینک‌های فعال را از بخش اشتراک‌ها مدیریت کنید."
        : "Open an issued credential. Choose the fields to disclose and set an expiry date. Manage existing links under Shares.",
    },
    {
      href: "/verify",
      Icon: ShieldCheck,
      device: "scanner" as const,
      label: fa ? "اعتبارسنجی" : "Verify a credential",
      instructions: fa
        ? "متن مدرک را در کادر بگذارید. می‌بینید امضا درست است، چه کسی صادر کرده و باطل نشده باشد. لازم نیست وارد حساب شوید."
        : "Paste a signed credential or presentation. Check the signature, issuer and revocation status in the result. Verification is available without signing in.",
    },
  ] as const;
}
