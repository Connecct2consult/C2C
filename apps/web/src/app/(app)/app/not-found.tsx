import Link from "next/link";
import { getTranslations } from "next-intl/server";

/** Inside the signed-in app: keeps the sidebar, and says the page may simply not be open to this
 *  account (pages a person has no access to are deliberately shown as "not found"). */
export default async function AppNotFound() {
  const t = await getTranslations("app");
  return (
    <div className="flex flex-col items-start gap-3 py-10">
      <p className="text-sm font-medium text-text-muted">404</p>
      <h1 className="font-display text-3xl text-navy">{t("notFoundTitle")}</h1>
      <p className="max-w-xl text-text-muted">{t("notFoundBody")}</p>
      <Link href="/app" className="mt-2 text-accent underline-offset-2 hover:underline">
        {t("notFoundBack")}
      </Link>
    </div>
  );
}
