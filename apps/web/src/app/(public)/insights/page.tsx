import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { TopicSwitcher } from "@/components/site/demos";
import { CtaBand, PageHero } from "@/components/site/blocks";
import { Icon, type IconName } from "@/components/site/icons";
import { ButtonLink, Section, Tag } from "@/components/site/ui";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.insights");
  return pageMetadata({ path: "/insights", title: t("metaTitle"), description: t("metaDescription") });
}

const TOPIC_ICONS: IconName[] = ["calculator", "chart", "cpu", "globe"];

/** Placeholder until articles exist (EXECUTION_PLAN M3: placeholder CMS approach). No invented posts. */
export default async function InsightsPage() {
  const demos = await getTranslations("site.demos");
  const t = await getTranslations("site.insights");
  const c = await getTranslations("site.common");
  const topics = t.raw("topics") as { title: string; body: string }[];
  return (
    <>
      <PageHero
        aside={<TopicSwitcher t={demos.raw("topics") as never} topics={t.raw("topics") as never} />}
        breadcrumb={<Breadcrumbs page="insights" />} eyebrow={t("eyebrow")} title={t("title")} lead={t("lead")} />
      <Section>
        <div className="reveal mb-14 flex flex-col items-start gap-5 rounded-3xl border border-dashed border-border-strong bg-surface p-8 sm:flex-row sm:items-center sm:justify-between sm:p-10">
          <div className="flex items-start gap-5">
            <span className="inline-grid size-12 shrink-0 place-items-center rounded-2xl bg-accent-soft text-accent">
              <Icon name="book" className="size-6" />
            </span>
            <div className="flex flex-col gap-2">
              <h2 className="font-display text-2xl text-navy">{t("emptyTitle")}</h2>
              <p className="max-w-xl leading-relaxed text-text-muted">{t("emptyBody")}</p>
            </div>
          </div>
          <ButtonLink href="/contact" variant="secondary" arrow>
            {t("emptyCta")}
          </ButtonLink>
        </div>
        <h2 className="eyebrow mb-6 text-text-muted">{t("topicsTitle")}</h2>
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {topics.map((topic, i) => (
            <li key={topic.title} className="reveal flex flex-col gap-4 rounded-2xl border border-border bg-surface p-7">
              <div className="flex items-center justify-between">
                <Icon name={TOPIC_ICONS[i]} className="size-6 text-accent" />
                <Tag>{c("comingSoon")}</Tag>
              </div>
              <h3 className="font-display text-2xl leading-tight text-navy">{topic.title}</h3>
              <p className="text-[0.95rem] leading-relaxed text-text-muted">{topic.body}</p>
            </li>
          ))}
        </ul>
      </Section>
      <CtaBand />
    </>
  );
}
