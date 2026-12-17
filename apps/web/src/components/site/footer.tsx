import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Wordmark } from "@/components/wordmark";
import { Icon } from "./icons";
import { Container } from "./ui";
import { isStaticSite } from "@/lib/site/static-site";

/** Sign-in and sign-up live in the app, which is not part of the GitHub Pages build. */
const hideAppLink = (href: string) => isStaticSite() && (href === "/login" || href === "/register");

export async function SiteFooter() {
  const t = await getTranslations("site");
  const cols = [
    {
      title: t("footer.services"),
      links: [
        ["/advisory", t("nav.advisory")],
        ["/ai", t("nav.ai")],
        ["/business-solutions", t("nav.solutions")],
        ["/pricing", t("nav.pricing")],
      ],
    },
    {
      title: t("footer.company"),
      links: [
        ["/about", t("nav.about")],
        ["/industries", t("nav.industries")],
        ["/insights", t("nav.insights")],
        ["/contact", t("nav.contact")],
      ],
    },
    {
      title: t("footer.account"),
      links: [
        ["/login", t("nav.logIn")],
        ["/register", t("footer.createAccount")],
        ["/book-consultation", t("nav.book")],
      ],
    },
  ] as const;

  return (
    <footer className="border-t border-border bg-surface">
      <Container className="py-16 sm:py-20">
        <div className="grid gap-12 lg:grid-cols-[1.4fr_2fr]">
          <div className="flex max-w-sm flex-col gap-5">
            <Wordmark />
            <p className="text-[0.95rem] leading-relaxed text-text-muted">{t("footer.tagline")}</p>
            <p className="flex items-start gap-2.5 text-sm text-text-muted">
              <Icon name="pin" className="mt-0.5 size-4" />
              <span>{t("footer.contactLine")}</span>
            </p>
            <p className="flex items-start gap-2.5 text-sm text-text-muted">
              <Icon name="globe" className="mt-0.5 size-4" />
              <span>{t("footer.regions")}</span>
            </p>
          </div>
          <div className="grid grid-cols-2 gap-10 sm:grid-cols-3">
            {cols.map((col) => (
              <div key={col.title}>
                <h2 className="eyebrow mb-4 text-text-muted">{col.title}</h2>
                <ul className="grid gap-3">
                  {col.links.filter(([href]) => !hideAppLink(href)).map(([href, label]) => (
                    <li key={href}>
                      <Link href={href} className="text-[0.95rem] text-text transition-colors hover:text-accent">
                        {label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>

        <p className="mt-14 max-w-3xl text-xs leading-relaxed text-text-muted">{t("footer.disclaimer")}</p>

        <div className="mt-8 flex flex-col gap-4 border-t border-border pt-8 text-sm text-text-muted sm:flex-row sm:items-center sm:justify-between">
          <p>{t("footer.rights")}</p>
          <div className="flex flex-wrap items-center gap-6">
            <Link href="/privacy" className="hover:text-navy">
              {t("footer.privacy")}
            </Link>
            <Link href="/terms" className="hover:text-navy">
              {t("footer.terms")}
            </Link>
            <a href="#top" className="inline-flex items-center gap-1.5 hover:text-navy">
              {t("footer.backToTop")}
              <Icon name="arrowUpRight" className="size-3.5 -rotate-45" />
            </a>
          </div>
        </div>
      </Container>
    </footer>
  );
}
