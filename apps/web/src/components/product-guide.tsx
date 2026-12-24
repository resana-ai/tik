import { ArrowLeft, Plus, ClipboardCheck, ShieldCheck, Wallet } from "lucide-react";
import { Link } from "@/i18n/navigation";

export function ProductGuide({ fa }: { fa: boolean }) {
  const steps = [
    {
      Icon: ClipboardCheck,
      title: fa ? "بگویید چه چیزی بررسی شود" : "Choose the scope",
      description: fa
        ? "کارفرما مشخص می‌کند کدام مدرک لازم است و درخواست را برای صاحب مدرک می‌فرستد."
        : "The employer chooses the checks and sends a request to the credential holder.",
    },
    {
      Icon: ShieldCheck,
      title: fa ? "اجازهٔ صاحب مدرک را بگیرید" : "Request consent",
      description: fa
        ? "فرد جزئیات درخواست را می‌بیند و برای هر بررسی جداگانه تصمیم می‌گیرد."
        : "The applicant reviews the request and decides which checks to authorise.",
    },
    {
      Icon: Wallet,
      title: fa ? "مدرک را به‌اشتراک بگذارید" : "Share a credential",
      description: fa
        ? "از کیف مدارک یک لینک زمان‌دار بسازید. گیرنده می‌تواند اعتبار مدرک را با کد آن بررسی کند."
        : "Create an expiring wallet link. The recipient can verify the credential with its code.",
    },
  ];
  return (
    <section className="product-guide" aria-labelledby="guide-title">
      <div>
        <h2 id="guide-title">{fa ? "از درخواست تا مدرک تأییدشده" : "From request to credential"}</h2>
        <p>
          {fa
            ? "یک بار با حساب رسانا وارد شوید. دسترسی هر سازمان را از کیف مدارکتان مدیریت کنید."
            : "Sign in with Resana. Manage each organisation’s access from your credential wallet."}
        </p>
        <Link href="/verify">
          {fa ? "بررسی اصالت مدرک" : "Verify a credential"}
          <ArrowLeft aria-hidden className="size-5 ltr:rotate-180" />
        </Link>
      </div>
      <div>
        {steps.map(({ Icon, title, description }, index) => (
          <details key={title} open={index === 0}>
            <summary>
              <Icon aria-hidden />
              {title}
              <Plus aria-hidden />
            </summary>
            <p>{description}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
