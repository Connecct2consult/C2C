import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { JsonLd, faqData } from "@/components/site/json-ld";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { PricingBuilder, type BuilderItem } from "@/components/site/demos";
import { CtaBand, Faq, PageHero } from "@/components/site/blocks";
import { OfferBanner, PackageCard, PriceList, type Package, type PriceArea } from "@/components/site/pricing";
import { ArrowLink, ButtonLink, CheckList, Container, Section, SectionHeader } from "@/components/site/ui";
import { PLANS } from "@/lib/site/config";
import { formatPrice } from "@/lib/site/format";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.pricing");
  return pageMetadata({ path: "/pricing", title: t("metaTitle"), description: t("metaDescription") });
}

type Department = { name: string; price: string; body: string };
type Commercial = { name: string; value: string; body: string };
type Partner = { name: string; first: string; recurring: string; model: string };

export default async function PricingPage() {
  const t = await getTranslations("site.pricing");
  const demos = await getTranslations("site.demos");
  const builderItems: BuilderItem[] = [];
  for (const area of t.raw("areas") as { key: string; nav: string; lists: { title?: string; items: { name: string; price: string }[] }[] }[]) {
    const found = area.lists.flatMap((l) => l.items.map((it) => ({ ...it, list: l.title }))).find((it) => /^(From )?\$[\d,]+\/mo$/.test(it.price));
    if (found && builderItems.length < 7) {
      builderItems.push({ id: area.key, area: area.nav, name: found.list && found.name.length < 14 ? `${found.list}: ${found.name}` : found.name, price: found.price, amount: Number(found.price.replace(/[^\d]/g, "")) });
    }
  }
  const c = await getTranslations("site.common");
  const flagship = t.raw("flagship") as Package[];
  const areas = t.raw("areas") as PriceArea[];
  const departments = t.raw("departments") as Department[];
  const commercial = t.raw("commercial") as Commercial[];
  const partners = t.raw("partners") as Partner[];
  const jump = [
    ...areas.map((a) => ({ href: `#${a.key}`, label: a.nav })),
    { href: "#back-office-os", label: t("osNav") },
    { href: "#departments", label: t("departmentsNav") },
    { href: "#partners", label: t("partnersNav") },
  ];

  return (
    <>
      <JsonLd data={faqData(t.raw("faq") as { q: string; a: string }[])} />
      <PageHero
        aside={<PricingBuilder t={demos.raw("pricing") as never} items={builderItems} />}
        breadcrumb={<Breadcrumbs page="pricing" />}
        eyebrow={t("eyebrow")}
        title={t("title")}
        lead={t("lead")}
        actions={
          <>
            <ButtonLink href="/book-consultation" size="lg" arrow>
              {t("offerCta")}
            </ButtonLink>
            <ButtonLink href="#catalogue" variant="secondary" size="lg">
              {t("jumpLabel")}
            </ButtonLink>
          </>
        }
      />

      {/* ── Flagship plans ─────────────────────────────────────── */}
      <Section id="flagship">
        <SectionHeader eyebrow={t("flagshipEyebrow")} title={t("flagshipTitle")} lead={t("flagshipLead")} />
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {flagship.map((pkg) => (
            <PackageCard
              key={pkg.key ?? pkg.name}
              pkg={pkg}
              popularLabel={t("popular")}
              cta={{ href: pkg.key === "enterprise" ? "/contact" : "/book-consultation", label: t("flagshipCta") }}
            />
          ))}
        </div>
        <div className="mt-10">
          <OfferBanner
            title={t("offerTitle")}
            body={t("offerBody")}
            action={
              <ButtonLink href="/book-consultation" arrow>
                {t("offerCta")}
              </ButtonLink>
            }
          />
        </div>
      </Section>

      {/* ── Service catalogue ──────────────────────────────────── */}
      <div id="catalogue" className="border-y border-border bg-surface-muted/60">
        <Container className="pt-16 sm:pt-20">
          <nav aria-label={t("jumpLabel")} className="reveal flex flex-col gap-4">
            <p className="eyebrow text-text-muted">{t("jumpLabel")}</p>
            <ul className="flex flex-wrap gap-2">
              {jump.map((j) => (
                <li key={j.href}>
                  <a
                    href={j.href}
                    className="inline-flex min-h-10 items-center rounded-full border border-border bg-surface px-4 text-sm text-navy transition-colors hover:border-border-strong hover:bg-bg"
                  >
                    {j.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </Container>
        {areas.map((area) => (
          <section key={area.key} id={area.key} aria-labelledby={`${area.key}-title`} className="py-16 sm:py-20">
            <Container>
              <div className="reveal mb-10 flex max-w-3xl flex-col gap-3">
                <p className="eyebrow flex items-center gap-3 text-accent">
                  {area.number ? <span className="text-coral">{area.number}</span> : <span aria-hidden className="h-px w-6 bg-current opacity-60" />}
                  {area.eyebrow}
                </p>
                <h2 id={`${area.key}-title`} className="display-md text-navy">
                  {area.title}
                </h2>
                {area.lead ? <p className="text-lg leading-relaxed text-text-muted">{area.lead}</p> : null}
              </div>
              {area.packages ? (
                <div className="mb-6 grid gap-5 md:grid-cols-3">
                  {area.packages.map((pkg) => (
                    <PackageCard key={pkg.name} pkg={pkg} popularLabel={t("popular")} />
                  ))}
                </div>
              ) : null}
              <div className="grid gap-6">
                {area.lists.map((group, i) => (
                  <PriceList key={group.title ?? i} group={group} />
                ))}
              </div>
              {area.note ? (
                <p className="reveal mt-6 max-w-4xl rounded-2xl border border-border bg-surface px-6 py-4 text-[0.95rem] leading-relaxed text-text-muted">
                  <strong className="font-semibold text-navy">{area.note.title}: </strong>
                  {area.note.body}
                </p>
              ) : null}
            </Container>
          </section>
        ))}
      </div>

      {/* ── C2C AI Back Office OS (subscription plans) ─────────── */}
      <Section id="back-office-os">
        <SectionHeader eyebrow={t("osEyebrow")} title={t("osTitle")} />
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {PLANS.map((plan) => {
            const enterprise = plan.monthly === null;
            return (
              <PackageCard
                key={plan.key}
                pkg={{
                  name: t(`plans.${plan.key}.name`),
                  price: enterprise ? t("custom") : formatPrice(plan.monthly),
                  period: enterprise ? undefined : "/mo",
                  popular: plan.featured,
                  tagline: t(`plans.${plan.key}.tagline`),
                  features: t.raw(`plans.${plan.key}.features`) as string[],
                }}
                popularLabel={t("popular")}
                note={plan.setup ? t("setupFee", { amount: formatPrice(plan.setup) }) : undefined}
                cta={{ href: enterprise ? "/contact" : "/register", label: t(`plans.${plan.key}.cta`) }}
              />
            );
          })}
        </div>
        <p className="mt-6 text-sm text-text-muted">{t("osNote")}</p>
        <div className="reveal mt-12 grid gap-8 rounded-3xl border border-border bg-surface p-7 sm:p-10 lg:grid-cols-[1.3fr_1fr] lg:gap-14">
          <div className="flex flex-col gap-4">
            <p className="eyebrow text-accent">{t("creditsEyebrow")}</p>
            <h3 className="font-display text-2xl text-navy sm:text-3xl">{t("creditsTitle")}</h3>
            <p className="leading-relaxed text-text-muted">{t("creditsBody")}</p>
          </div>
          <CheckList items={t.raw("creditsPoints") as string[]} className="self-center" />
        </div>
      </Section>

      {/* ── Human + AI departments ─────────────────────────────── */}
      <Section id="departments" tone="muted">
        <SectionHeader eyebrow={t("departmentsEyebrow")} title={t("departmentsTitle")} />
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {departments.map((d) => (
            <li key={d.name} className="reveal flex flex-col gap-3 rounded-3xl border border-border bg-bg p-7">
              <h3 className="text-sm font-semibold text-navy">{d.name}</h3>
              <p className="font-display text-3xl text-accent">{d.price}</p>
              <p className="leading-relaxed text-text-muted">{d.body}</p>
            </li>
          ))}
        </ul>
      </Section>

      {/* ── Commercial model ───────────────────────────────────── */}
      <Section>
        <SectionHeader eyebrow={t("commercialEyebrow")} title={t("commercialTitle")} />
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {commercial.map((m) => (
            <li key={m.name} className="reveal flex flex-col gap-2 rounded-3xl border border-border bg-surface p-7">
              <h3 className="text-sm font-semibold text-text-muted">{m.name}</h3>
              <p className="font-display text-2xl text-navy">{m.value}</p>
              <p className="text-[0.95rem] leading-relaxed text-text-muted">{m.body}</p>
            </li>
          ))}
        </ul>
      </Section>

      {/* ── Partner programme ──────────────────────────────────── */}
      <Section id="partners" tone="muted">
        <SectionHeader
          eyebrow={t("partnersEyebrow")}
          title={t("partnersTitle")}
          lead={t("partnersLead")}
          action={<ArrowLink href="/contact">{t("partnersCta")}</ArrowLink>}
        />
        <div className="reveal overflow-x-auto rounded-3xl border border-border bg-bg">
          <table className="w-full min-w-[40rem] text-start text-[0.95rem]">
            <thead>
              <tr className="border-b border-border">
                {(["partner", "first", "recurring", "model"] as const).map((k) => (
                  <th key={k} scope="col" className="px-6 py-4 text-start text-xs font-normal text-text-muted">
                    {t(`partnersHead.${k}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {partners.map((p) => (
                <tr key={p.name} className="border-b border-border last:border-0">
                  <th scope="row" className="px-6 py-4 text-start font-semibold text-navy">
                    {p.name}
                  </th>
                  <td className="px-6 py-4 font-semibold text-accent">{p.first}</td>
                  <td className="px-6 py-4 text-text">{p.recurring}</td>
                  <td className="px-6 py-4 text-text-muted">{p.model}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-5 max-w-3xl text-sm leading-relaxed text-text-muted">{t("partnersNote")}</p>
      </Section>

      <Section>
        <p className="mb-16 max-w-4xl text-sm leading-relaxed text-text-muted">{t("disclaimer")}</p>
        <Faq title={c("faq")} items={t.raw("faq") as { q: string; a: string }[]} />
      </Section>

      <CtaBand />
    </>
  );
}
