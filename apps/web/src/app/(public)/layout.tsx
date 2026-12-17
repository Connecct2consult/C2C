import { getTranslations } from "next-intl/server";
import { SiteFooter } from "@/components/site/footer";
import { SiteNav, type NavLabels } from "@/components/site/site-nav";

const NAV_KEYS = [
  "label", "services", "servicesIntro", "advisory", "advisoryDesc", "ai", "aiDesc", "solutions", "solutionsDesc",
  "industries", "pricing", "insights", "about", "contact", "book", "bookShort", "logIn", "openMenu", "closeMenu", "toggleTheme",
] as const;

/** Frame for every public website page: skip link, header, footer. (The draft notice was removed
 *  on 2026-12-17 after the founder approved the copy, DECISION_LOG D-12.) */
export default async function PublicLayout({ children }: LayoutProps<"/">) {
  const t = await getTranslations("site");
  const labels = Object.fromEntries(NAV_KEYS.map((k) => [k, t(`nav.${k}`)])) as NavLabels;
  return (
    <div id="top" className="flex min-h-screen flex-col">
      <a
        href="#main"
        className="sr-only z-50 rounded-full bg-navy px-4 py-2 text-sm text-bg focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        {t("skip")}
      </a>
      <SiteNav l={labels} />
      <main id="main" className="flex-1">
        {children}
      </main>
      <SiteFooter />
    </div>
  );
}
