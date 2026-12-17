import Link from "next/link";
import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { CtaBand } from "@/components/site/blocks";
import { Icon, type IconName } from "@/components/site/icons";
import { JsonLd, organizationData, websiteData } from "@/components/site/json-ld";
import { OfferBanner, type Package } from "@/components/site/pricing";
import { ArrowLink, ButtonLink, Container, Eyebrow, IconBadge, Section, SectionHeader, Tag } from "@/components/site/ui";
import { CommandCenterVisual } from "@/components/site/visuals";
import { Waves } from "@/components/site/waves";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.home");
  return pageMetadata({ path: "/", title: `Connect2Consult — ${t("metaTitle")}`, description: t("metaDescription"), absoluteTitle: true });
}

type Employee = { key: string; name: string; role: string; stage: string };
const EMPLOYEE_ICONS: Record<string, IconName> = {
  executive: "compass", finance: "calculator", fpa: "chart", analyst: "search",
  marketing: "target", sales: "handshake", operations: "workflow", communication: "message",
};
const PILLAR_ICONS: Record<string, IconName> = {
  finance: "calculator", launch: "rocket", growth: "target", operations: "workflow", technology: "layers", ai: "spark",
};
const INDUSTRY_ICONS: Record<string, IconName> = {
  startups: "rocket", sme: "building", services: "briefcase", ecommerce: "store", crossborder: "globe", investors: "coins",
};

export default async function HomePage() {
  const t = await getTranslations("site.home");
  const site = await getTranslations("site");
  const employees = site.raw("employees") as Employee[];
  const industries = site.raw("industries.items") as { key: string; title: string; body: string }[];
  const pillars = t.raw("pillars") as { key: string; title: string; items: string; href: string }[];
  const journey = t.raw("journey") as string[];
  const flagship = site.raw("pricing.flagship") as Package[];
  const principleIcons: IconName[] = ["globe", "layers", "shield", "workflow", "cpu", "scale"];

  return (
    <>
      <JsonLd data={[organizationData(t("metaDescription")), websiteData()]} />
      {/* ── Hero ─────────────────────────────────────────────── */}
      <section className="relative overflow-hidden">
        <Waves />
        <Container className="relative grid items-center gap-16 pt-16 pb-28 sm:pt-24 lg:grid-cols-[1.05fr_1fr] lg:gap-12 lg:pb-36">
          <div className="flex flex-col gap-7">
            <Eyebrow className="rise">{t("heroEyebrow")}</Eyebrow>
            <h1 className="display-xl rise text-navy" style={{ "--d": "80ms" } as React.CSSProperties}>
              {t("heroTitle")} <span className="text-accent">{t("heroTitleAccent")}</span>
            </h1>
            <p className="rise max-w-xl text-lg leading-relaxed text-text-muted sm:text-xl" style={{ "--d": "160ms" } as React.CSSProperties}>
              {t("heroLead")}
            </p>
            <div className="rise flex flex-wrap gap-3" style={{ "--d": "240ms" } as React.CSSProperties}>
              <ButtonLink href="/book-consultation" size="lg" arrow>
                {t("heroPrimary")}
              </ButtonLink>
              <ButtonLink href="/pricing" variant="secondary" size="lg">
                {t("heroSecondary")}
              </ButtonLink>
            </div>
            <ul className="rise mt-4 grid gap-3 border-t border-border pt-7 sm:grid-cols-3 sm:gap-5" style={{ "--d": "320ms" } as React.CSSProperties}>
              {(t.raw("heroPoints") as string[]).map((p, i) => (
                <li key={p} className="flex items-start gap-2.5 text-sm leading-snug text-text-muted">
                  <Icon name={(["shield", "scale", "lock"] as const)[i]} className="mt-0.5 size-4 text-accent" />
                  {p}
                </li>
              ))}
            </ul>
            <p className="rise font-mono text-[0.72rem] tracking-[0.14em] text-text-muted uppercase" style={{ "--d": "380ms" } as React.CSSProperties}>
              {t("heroRegions")}
            </p>
          </div>
          <div className="rise lg:ps-6" style={{ "--d": "260ms" } as React.CSSProperties}>
            <CommandCenterVisual />
          </div>
        </Container>
      </section>

      {/* ── Six service pillars + client journey ───────────────── */}
      <Section tone="muted">
        <SectionHeader eyebrow={t("pillarsEyebrow")} title={t("pillarsTitle")} lead={t("pillarsLead")} />
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {pillars.map((p) => (
            <li key={p.key} className="reveal">
              <Link
                href={p.href}
                className="group flex h-full flex-col gap-5 rounded-3xl border border-border bg-bg p-7 transition-all duration-300 hover:-translate-y-1 hover:border-border-strong hover:shadow-lift"
              >
                <div className="flex items-center justify-between">
                  <IconBadge name={PILLAR_ICONS[p.key] ?? "spark"} />
                  <Icon name="arrowUpRight" className="size-5 text-text-muted transition-colors group-hover:text-accent" />
                </div>
                <h3 className="font-display text-2xl text-navy">{p.title}</h3>
                <p className="text-[0.95rem] leading-relaxed text-text-muted">{p.items}</p>
              </Link>
            </li>
          ))}
        </ul>
        <div className="reveal mt-14 flex flex-col gap-6">
          <p className="max-w-2xl text-lg leading-relaxed text-text-muted">{t("journeyLead")}</p>
          <ol className="relative grid grid-cols-2 gap-y-6 sm:grid-cols-3 lg:grid-cols-6">
            <span aria-hidden className="absolute top-[1.1rem] right-[8%] left-[8%] hidden h-px bg-gradient-to-r from-border-strong via-coral/60 to-border-strong lg:block" />
            {journey.map((step, i) => (
              <li key={step} className="relative flex flex-col items-center gap-3 text-center">
                <span className="relative z-10 inline-grid size-9 place-items-center rounded-full border border-border bg-surface font-mono text-xs text-accent shadow-soft">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <span className="text-sm font-semibold tracking-[0.16em] text-navy uppercase">{step}</span>
              </li>
            ))}
          </ol>
        </div>
      </Section>

      {/* ── How it works ─────────────────────────────────────── */}
      <Section>
        <div className="grid gap-14 lg:grid-cols-[1fr_1.25fr] lg:gap-20">
          <div className="reveal flex flex-col gap-5 lg:sticky lg:top-32 lg:self-start">
            <Eyebrow>{t("howEyebrow")}</Eyebrow>
            <h2 className="display-md text-navy">{t("howTitle")}</h2>
            <p className="text-lg leading-relaxed text-text-muted">{t("howLead")}</p>
          </div>
          <ol className="relative flex flex-col">
            <span aria-hidden className="absolute top-3 bottom-3 left-[1.375rem] w-px bg-gradient-to-b from-accent/50 via-border to-border" />
            {(t.raw("howSteps") as { title: string; body: string }[]).map((s, i) => (
              <li key={s.title} className="reveal relative flex gap-6 pb-12 last:pb-0">
                <span className="relative z-10 inline-grid size-11 shrink-0 place-items-center rounded-full border border-border bg-surface font-mono text-sm text-accent shadow-soft">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <div className="flex flex-col gap-2 pt-2">
                  <h3 className="text-xl font-medium text-navy">{s.title}</h3>
                  <p className="max-w-md leading-relaxed text-text-muted">{s.body}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </Section>

      {/* ── AI workforce ─────────────────────────────────────── */}
      <Section tone="ink" className="relative overflow-hidden">
        <Waves tone="ink" className="opacity-80" />
        <div className="relative flex flex-col gap-12">
          <div className="reveal flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
            <div className="flex max-w-2xl flex-col gap-4">
              <p className="eyebrow flex items-center gap-2.5 text-on-ink-accent">
                <span aria-hidden className="h-px w-6 bg-current opacity-60" />
                {t("workforceEyebrow")}
              </p>
              <h2 className="display-md text-on-ink">{t("workforceTitle")}</h2>
              <p className="text-lg leading-relaxed text-on-ink-muted">{t("workforceLead")}</p>
            </div>
            <ButtonLink href="/ai" variant="outlineLight" arrow>
              {t("workforceCta")}
            </ButtonLink>
          </div>
          <ul className="grid gap-px overflow-hidden rounded-3xl border border-white/10 bg-white/10 sm:grid-cols-2 lg:grid-cols-4">
            {employees.map((e) => (
              <li key={e.key} className="reveal group flex flex-col gap-4 bg-ink p-6 transition-colors duration-300 hover:bg-ink-raised">
                <div className="flex items-center justify-between">
                  <span className="inline-grid size-10 place-items-center rounded-xl border border-white/10 bg-white/5 text-on-ink-accent transition-colors group-hover:border-on-ink-accent/40">
                    <Icon name={EMPLOYEE_ICONS[e.key] ?? "spark"} />
                  </span>
                  <span className="font-mono text-[0.65rem] tracking-wider text-on-ink-muted uppercase">{e.stage}</span>
                </div>
                <h3 className="text-lg font-medium text-on-ink">{e.name}</h3>
                <p className="text-sm leading-relaxed text-on-ink-muted">{e.role}</p>
              </li>
            ))}
          </ul>
        </div>
      </Section>

      {/* ── Principles ───────────────────────────────────────── */}
      <Section>
        <SectionHeader eyebrow={t("principlesEyebrow")} title={t("principlesTitle")} align="center" />
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {(t.raw("principles") as { title: string; body: string }[]).map((p, i) => (
            <div key={p.title} className="reveal flex flex-col gap-4 rounded-3xl border border-border p-7 transition-colors duration-300 hover:border-border-strong hover:bg-surface">
              <Icon name={principleIcons[i]} className="size-6 text-accent" />
              <h3 className="text-lg font-medium text-navy">{p.title}</h3>
              <p className="text-[0.95rem] leading-relaxed text-text-muted">{p.body}</p>
            </div>
          ))}
        </div>
      </Section>

      {/* ── Industries ───────────────────────────────────────── */}
      <Section tone="muted">
        <SectionHeader
          eyebrow={t("industriesEyebrow")}
          title={t("industriesTitle")}
          action={<ArrowLink href="/industries">{t("industriesCta")}</ArrowLink>}
        />
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {industries.map((ind) => (
            <li key={ind.key} className="reveal">
              <Link
                href={`/industries#${ind.key}`}
                className="group flex h-full items-start gap-4 rounded-3xl border border-border bg-bg p-6 transition-all duration-300 hover:-translate-y-0.5 hover:border-border-strong hover:shadow-soft"
              >
                <Icon name={INDUSTRY_ICONS[ind.key] ?? "building"} className="mt-0.5 size-5 text-accent" />
                <span className="flex flex-1 flex-col gap-1.5">
                  <span className="font-medium text-navy">{ind.title}</span>
                  <span className="text-sm leading-relaxed text-text-muted">{ind.body}</span>
                </span>
                <Icon name="arrowUpRight" className="size-4 text-text-muted opacity-0 transition-all duration-300 group-hover:opacity-100" />
              </Link>
            </li>
          ))}
        </ul>
      </Section>

      {/* ── Pricing teaser ───────────────────────────────────── */}
      <Section>
        <SectionHeader
          eyebrow={t("pricingEyebrow")}
          title={t("pricingTitle")}
          lead={t("pricingLead")}
          action={<ArrowLink href="/pricing">{t("pricingCta")}</ArrowLink>}
        />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {flagship.map((plan) => (
            <Link
              key={plan.key ?? plan.name}
              href="/pricing#flagship"
              className={`reveal group flex flex-col gap-4 rounded-3xl border bg-surface p-7 transition-all duration-300 hover:-translate-y-1 hover:shadow-lift ${
                plan.popular ? "border-coral/45 ring-1 ring-coral/20" : "border-border"
              }`}
            >
              <div className="flex min-h-7 items-center justify-between gap-3">
                <span className="text-[0.8rem] font-semibold tracking-[0.16em] text-navy uppercase">{plan.name}</span>
                {plan.popular ? <Tag tone="accent">{site("pricing.popular")}</Tag> : null}
              </div>
              <p className="flex items-baseline gap-1.5">
                <span className="font-display text-4xl text-navy">{plan.price}</span>
                {plan.period ? <span className="text-text-muted">{plan.period}</span> : null}
              </p>
              <p className="text-sm leading-relaxed text-text-muted">{plan.tagline}</p>
            </Link>
          ))}
        </div>
        <div className="mt-8">
          <OfferBanner
            title={t("offerTitle")}
            body={t("offerBody")}
            action={
              <ButtonLink href="/book-consultation" arrow>
                {t("heroPrimary")}
              </ButtonLink>
            }
          />
        </div>
      </Section>

      <CtaBand />
    </>
  );
}
