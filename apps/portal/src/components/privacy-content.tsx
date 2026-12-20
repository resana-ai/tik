import { Card } from "@resana/ui/card";
import { getTranslations } from "next-intl/server";

/** The public privacy page remains reachable without an invitation or account. */
export async function PrivacyContent() {
  const t = await getTranslations("privacy");
  const sections = ["whoAsks", "whatWeKeep", "whoSees", "yourRights", "noAccount", "contact"] as const;
  return (
    <>
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <p className="text-sm text-muted">{t("intro")}</p>
      {sections.map((key) => (
        <Card key={key} className="space-y-1 p-5">
          <h2 className="font-bold">{t(`${key}.title`)}</h2>
          <p className="text-sm">{t(`${key}.body`)}</p>
        </Card>
      ))}
    </>
  );
}
