import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { JsonLd, serviceData } from "@/components/site/json-ld";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { AiTeamDemo } from "@/components/site/demos";
import { CtaBand, PageHero } from "@/components/site/blocks";
import { Icon, type IconName } from "@/components/site/icons";
import { ArrowLink, ButtonLink, CheckList, IconBadge, Section, SectionHeader, Tag } from "@/components/site/ui";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.ai");
  return pageMetadata({ path: "/ai", title: t("metaTitle"), description: t("metaDescription") });
}

const FEATURE_ICONS: Record<string, IconName> = {
  tasks: "message", orchestration: "workflow", progress: "eye", approvals: "shield", knowledge: "book", credits: "coins",
};
const EMPLOYEE_ICONS: Record<string, IconName> = {
  executive: "compass", finance: "calculator", fpa: "chart", analyst: "search",
  marketing: "target", sales: "handshake", operations: "workflow", communication: "message",
};
const LEVEL_STYLES = [
  { icon: "bolt" as IconName, ring: "border-border", badge: "bg-surface-muted text-text-muted" },
  { icon: "shield" as IconName, ring: "border-accent/40 ring-1 ring-accent/15", badge: "bg-accent-soft text-accent" },
  { icon: "lock" as IconName, ring: "border-border", badge: "bg-navy text-bg" },
];

export default async function AiPage() {
  const demos = await getTranslations("site.demos");
  const t = await getTranslations("site.ai");
  const site = await getTranslations("site");
  const features = t.raw("features") as { key: string; title: string; body: string }[];
  const levels = t.raw("levels") as { name: string; body: string; items: string[] }[];
  const employees = site.raw("employees") as { key: string; name: string; role: string; stage: string }[];
  const security = t.raw("security") as { title: string; body: string }[];
  const securityIcons: IconName[] = ["layers", "file", "key", "users"];

  return (
    <>
      <JsonLd data={[serviceData({ name: t("metaTitle"), description: t("metaDescription"), path: "/ai", services: t.raw("services") as string[] })]} />
      <PageHero
        breadcrumb={<Breadcrumbs page="ai" />}
        eyebrow={t("eyebrow")}
        title={t("title")}
        lead={t("lead")}
        actions={
          <>
            <ButtonLink href="/book-consultation" size="lg" arrow>
              {t("primary")}
            </ButtonLink>
            <ButtonLink href="/pricing" variant="secondary" size="lg">
              {t("secondary")}
            </ButtonLink>
          </>
        }
        aside={<AiTeamDemo t={{ ...(demos.raw("ai") as Record<string, string>), example: demos("example") } as never} requests={demos.raw("ai.requests") as never} />}
      />

      <Section>
        <SectionHeader eyebrow={t("featuresEyebrow")} title={t("featuresTitle")} />
        <div className="grid gap-px overflow-hidden rounded-3xl border border-border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {features.map((f) => (
            <div key={f.key} className="reveal group flex flex-col gap-4 bg-surface p-8 transition-colors duration-300 hover:bg-bg">
              <IconBadge name={FEATURE_ICONS[f.key] ?? "spark"} className="transition-colors group-hover:border-accent/30" />
              <h3 className="text-lg font-medium text-navy">{f.title}</h3>
              <p className="leading-relaxed text-text-muted">{f.body}</p>
            </div>
          ))}
        </div>
      </Section>

      {/* ── C2C AI services (brochure 2026) ───────────────────── */}
      <Section tone="muted">
        <div className="grid gap-12 lg:grid-cols-[1.1fr_1fr] lg:gap-16">
          <div className="reveal flex flex-col gap-5">
            <p className="eyebrow text-accent">{t("servicesEyebrow")}</p>
            <h2 className="display-md text-navy">{t("servicesTitle")}</h2>
            <p className="text-lg leading-relaxed text-text-muted">{t("servicesLead")}</p>
            <p className="font-display text-xl text-accent">{t("principle")}</p>
            <ArrowLink href="/pricing#ai" className="mt-2">{t("servicesCta")}</ArrowLink>
          </div>
          <div className="reveal flex flex-col gap-8 rounded-3xl border border-border bg-bg p-7 sm:p-9">
            <CheckList items={t.raw("services") as string[]} />
            <div className="flex flex-col gap-3 border-t border-border pt-7">
              <p className="eyebrow text-text-muted">{t("rolesTitle")}</p>
              <ul className="flex flex-wrap gap-2">
                {(t.raw("roles") as string[]).map((r) => (
                  <li key={r} className="rounded-full border border-border bg-surface px-3.5 py-1.5 text-sm text-navy">
                    {r}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </Section>

      <Section>
        <SectionHeader eyebrow={t("levelsEyebrow")} title={t("levelsTitle")} lead={t("levelsLead")} />
        <div className="grid gap-5 lg:grid-cols-3">
          {levels.map((lvl, i) => (
            <div key={lvl.name} className={`reveal flex flex-col gap-5 rounded-3xl border bg-bg p-7 ${LEVEL_STYLES[i].ring}`}>
              <div className="flex items-center justify-between">
                <span className={`inline-grid size-10 place-items-center rounded-xl ${LEVEL_STYLES[i].badge}`}>
                  <Icon name={LEVEL_STYLES[i].icon} />
                </span>
                <span className="font-mono text-xs text-text-muted">0{i + 1}</span>
              </div>
              <div className="flex flex-col gap-2">
                <h3 className="font-display text-[1.65rem] leading-tight text-navy">{lvl.name}</h3>
                <p className="text-text-muted">{lvl.body}</p>
              </div>
              <CheckList items={lvl.items} className="border-t border-border pt-5" />
            </div>
          ))}
        </div>
      </Section>

      <Section tone="muted">
        <SectionHeader eyebrow={t("workforceEyebrow")} title={t("workforceTitle")} lead={t("workforceLead")} />
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {employees.map((e) => {
            const first = e.stage === employees[0].stage;
            return (
              <li key={e.key} className="reveal group flex flex-col gap-4 rounded-3xl border border-border bg-bg p-6 transition-colors duration-200 hover:border-border-strong">
                <div className="flex items-center justify-between">
                  <span className={`inline-grid size-10 place-items-center rounded-xl ${first ? "bg-accent-soft text-accent" : "bg-surface-muted text-text-muted"}`}>
                    <Icon name={EMPLOYEE_ICONS[e.key] ?? "spark"} />
                  </span>
                  <Tag tone={first ? "accent" : "neutral"}>{e.stage}</Tag>
                </div>
                <h3 className="text-lg font-medium text-navy">{e.name}</h3>
                <p className="text-sm leading-relaxed text-text-muted">{e.role}</p>
              </li>
            );
          })}
        </ul>
      </Section>

      <Section tone="ink">
        <div className="grid gap-12 lg:grid-cols-[1fr_1.6fr]">
          <div className="reveal flex flex-col gap-4">
            <p className="eyebrow text-on-ink-muted">{t("securityEyebrow")}</p>
            <h2 className="display-md text-on-ink">{t("securityTitle")}</h2>
          </div>
          <div className="grid gap-8 sm:grid-cols-2">
            {security.map((s, i) => (
              <div key={s.title} className="reveal flex flex-col gap-3 border-t border-white/15 pt-6">
                <Icon name={securityIcons[i]} className="size-6 text-on-ink-accent" />
                <h3 className="text-lg font-medium text-on-ink">{s.title}</h3>
                <p className="leading-relaxed text-on-ink-muted">{s.body}</p>
              </div>
            ))}
          </div>
        </div>
      </Section>

      <CtaBand />
    </>
  );
}
