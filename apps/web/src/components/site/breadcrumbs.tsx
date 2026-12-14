import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { siteUrl } from "@/lib/site/config";
import { Icon } from "./icons";

type Crumb = { label: string; href?: string };

/** Every inner page: its address, where its name lives in messages/en.json, and whether it sits under "Services". */
const PAGES = {
  advisory: { path: "/advisory", ns: "site.nav", key: "advisory", services: true },
  ai: { path: "/ai", ns: "site.nav", key: "ai", services: true },
  solutions: { path: "/business-solutions", ns: "site.nav", key: "solutions", services: true },
  industries: { path: "/industries", ns: "site.nav", key: "industries", services: false },
  pricing: { path: "/pricing", ns: "site.nav", key: "pricing", services: false },
  insights: { path: "/insights", ns: "site.nav", key: "insights", services: false },
  about: { path: "/about", ns: "site.nav", key: "about", services: false },
  contact: { path: "/contact", ns: "site.nav", key: "contact", services: false },
  book: { path: "/book-consultation", ns: "site.nav", key: "book", services: false },
  privacy: { path: "/privacy", ns: "site.footer", key: "privacy", services: false },
  terms: { path: "/terms", ns: "site.footer", key: "terms", services: false },
} as const;

export type BreadcrumbPage = keyof typeof PAGES;

/**
 * "Home › (Services ›) Page" trail at the top of every inner page (blueprint 4.2: clear breadcrumbs).
 * Also emits schema.org BreadcrumbList data so search engines can show the trail.
 */
export async function Breadcrumbs({ page }: { page: BreadcrumbPage }) {
  const { path, ns, key, services: inServices } = PAGES[page];
  const t = await getTranslations("site.breadcrumb");
  const label = (await getTranslations(ns))(key);
  const crumbs: Crumb[] = [{ label: t("home"), href: "/" }];
  if (inServices) crumbs.push({ label: t("services") });
  crumbs.push({ label });

  const base = siteUrl().replace(/\/$/, "");
  const linked = [
    { label: t("home"), url: `${base}/` },
    { label, url: `${base}${path}` },
  ];
  const data = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: linked.map((c, i) => ({ "@type": "ListItem", position: i + 1, name: c.label, item: c.url })),
  };

  return (
    <nav aria-label={t("label")} className="rise mb-2">
      <ol className="flex flex-wrap items-center gap-1.5 text-sm text-text-muted">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1;
          return (
            <li key={c.label} className="flex items-center gap-1.5">
              {c.href ? (
                <Link href={c.href} className="rounded-sm transition-colors hover:text-navy">
                  {c.label}
                </Link>
              ) : (
                <span aria-current={last ? "page" : undefined} className={last ? "font-medium text-navy" : undefined}>
                  {c.label}
                </span>
              )}
              {last ? null : <Icon name="chevronDown" className="size-3.5 -rotate-90 opacity-60" />}
            </li>
          );
        })}
      </ol>
      <script
        type="application/ld+json"
        // JSON.stringify output with "<" escaped cannot break out of the script element.
        dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, "\\u003c") }}
      />
    </nav>
  );
}
