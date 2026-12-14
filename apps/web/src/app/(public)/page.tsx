import Link from "next/link";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { CtaBand } from "@/components/site/blocks";
import { Icon, type IconName } from "@/components/site/icons";
import { OrganizationJsonLd } from "@/components/site/json-ld";
import { ArrowLink, ButtonLink, Card, CheckList, Container, Eyebrow, IconBadge, Section, SectionHeader, Tag } from "@/components/site/ui";
import { CommandCenterVisual } from "@/components/site/visuals";
import { PLANS } from "@/lib/site/config";
import { formatPrice } from "@/lib/site/format";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.home");
  return { title: { absolute: `Connect2Consult — ${t("metaTitle")}` }, description: t("metaDescription"), alternates: { canonical: "/" } };
}

type Employee = { key: string; name: string; role: string; stage: string };
const EMPLOYEE_ICONS: Record<string, IconName> = {
  executive: "compass", finance: "calculator", fpa: "chart", analyst: "search",
  marketing: "target", sales: "handshake", operations: "workflow", communication: "message",
};
const INDUSTRY_ICONS: Record<string, IconName> = {
  startups: "rocket", sme: "building", services: "briefcase", ecommerce: "store", crossborder: "globe", investors: "coins",
};

export default async function HomePage() {
  const t = await getTranslations("site.home");
  const site = await getTranslations("site");
  const employees = site.raw("employees") as Employee[];
  const industries = site.raw("industries.items") as { key: string; title: string; body: string }[];
  const pillars = [
    { href: "/advisory", icon: "chart" as const, title: t("advisoryTitle"), body: t("advisoryBody"), items: t.raw("advisoryItems") as string[] },
    { href: "/ai", icon: "cpu" as const, title: t("aiTitle"), body: t("aiBody"), items: t.raw("aiItems") as string[] },
    { href: "/business-solutions", icon: "globe" as const, title: t("solutionsTitle"), body: t("solutionsBody"), items: t.raw("solutionsItems") as string[] },
  ];
  const principleIcons: IconName[] = ["shield", "lock", "scale", "eye"];

  return (
    <>
      <OrganizationJsonLd description={t("metaDescription")} />
      {/* ── Hero ─────────────────────────────────────────────── */}
      <section className="relative overflow-hidden">
        <div aria-hidden className="bg-grid pointer-events-none absolute inset-0 opacity-70 [mask-image:radial-gradient(ellipse_70%_60%_at_70%_30%,black_10%,transparent_70%)]" />
        <div aria-hidden className="pointer-events-none absolute -top-56 right-[-15%] size-[48rem] rounded-full bg-accent/[0.08] blur-3xl" />
        <Container className="relative grid items-center gap-16 pt-16 pb-28 sm:pt-24 lg:grid-cols-[1.05fr_1fr] lg:gap-12 lg:pb-36">
          <div className="flex flex-col gap-7">
            <Eyebrow className="rise">{t("heroEyebrow")}</Eyebrow>
            <h1 className="display-xl rise text-navy" style={{ "--d": "80ms" } as React.CSSProperties}>
              {t("heroTitle")} <em className="text-accent italic">{t("heroTitleAccent")}</em>
            </h1>
            <p className="rise max-w-xl text-lg leading-relaxed text-text-muted sm:text-xl" style={{ "--d": "160ms" } as React.CSSProperties}>
              {t("heroLead")}
            </p>
            <div className="rise flex flex-wrap gap-3" style={{ "--d": "240ms" } as React.CSSProperties}>
              <ButtonLink href="/book-consultation" size="lg" arrow>
                {t("heroPrimary")}
              </ButtonLink>
              <ButtonLink href="/ai" variant="secondary" size="lg">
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
          </div>
          <div className="rise lg:ps-6" style={{ "--d": "260ms" } as React.CSSProperties}>
            <CommandCenterVisual />
          </div>
        </Container>
      </section>

      {/* ── Three pillars ─────────────────────────────────────── */}
      <Section tone="muted">
        <SectionHeader eyebrow={t("pillarsEyebrow")} title={t("pillarsTitle")} lead={t("pillarsLead")} />
        <div className="grid gap-5 lg:grid-cols-3">
          {pillars.map((p) => (
            <Card key={p.href} interactive className="reveal group bg-bg">
              <IconBadge name={p.icon} />
              <h3 className="mt-7 font-display text-[1.75rem] leading-tight text-navy">{p.title}</h3>
              <p className="mt-3 leading-relaxed text-text-muted">{p.body}</p>
              <CheckList items={p.items} className="mt-7 mb-8" />
              <ArrowLink href={p.href} className="mt-auto">
                {site("common.learnMore")}
                <span className="sr-only"> — {p.title}</span>
              </ArrowLink>
            </Card>
          ))}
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
        <div className="flex flex-col gap-12">
          <div className="reveal flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
            <div className="flex max-w-2xl flex-col gap-4">
              <p className="eyebrow flex items-center gap-2.5 text-on-ink-muted">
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
              <li key={e.key} className="reveal group flex flex-col gap-4 bg-ink p-6 transition-colors duration-300 hover:bg-[#18233a]">
                <div className="flex items-center justify-between">
                  <span className="inline-grid size-10 place-items-center rounded-xl border border-white/10 bg-white/5 text-[#a7c0ff] transition-colors group-hover:border-[#a7c0ff]/40">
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
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {(t.raw("principles") as { title: string; body: string }[]).map((p, i) => (
            <div key={p.title} className="reveal flex flex-col gap-4 rounded-2xl border border-border p-7 transition-colors duration-300 hover:border-border-strong hover:bg-surface">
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
                className="group flex h-full items-start gap-4 rounded-2xl border border-border bg-bg p-6 transition-all duration-300 hover:-translate-y-0.5 hover:border-border-strong hover:shadow-soft"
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
        <div className="grid gap-5 lg:grid-cols-3">
          {PLANS.map((plan) => (
            <Link
              key={plan.key}
              href="/pricing"
              className={`reveal group flex flex-col gap-5 rounded-2xl border p-7 transition-all duration-300 hover:-translate-y-1 hover:shadow-lift ${
                plan.featured ? "border-accent/40 bg-surface ring-1 ring-accent/20" : "border-border bg-surface"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-medium text-navy">{site(`pricing.plans.${plan.key}.name`)}</span>
                {plan.featured ? <Tag tone="accent">{site("pricing.popular")}</Tag> : null}
              </div>
              <p className="flex items-baseline gap-2">
                <span className="font-display text-5xl text-navy">
                  {plan.monthly === null ? site("pricing.custom") : formatPrice(plan.monthly)}
                </span>
                {plan.monthly !== null ? <span className="text-sm text-text-muted">{site("pricing.perMonth")}</span> : null}
              </p>
              <p className="text-sm leading-relaxed text-text-muted">{site(`pricing.plans.${plan.key}.tagline`)}</p>
            </Link>
          ))}
        </div>
      </Section>

      <CtaBand />
    </>
  );
}
