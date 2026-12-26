import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { EnquiryForm } from "@/components/site/enquiry-form";
import { Icon, type IconName } from "@/components/site/icons";
import { ArrowLink, Container, Eyebrow, Tag } from "@/components/site/ui";
import { ReplyClock } from "@/components/site/demos";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.contact");
  return pageMetadata({ path: "/contact", title: t("metaTitle"), description: t("metaDescription") });
}

export default async function ContactPage() {
  const demos = await getTranslations("site.demos");
  const t = await getTranslations("site.contact");
  const c = await getTranslations("site.common");
  // No phone, by decision (DECISION_LOG D-37). The email is shown once its mailbox receives mail.
  const details: { icon: IconName; label: string; value?: string }[] = [
    { icon: "mail", label: t("email") },
    { icon: "pin", label: t("office"), value: t("officeValue") },
    { icon: "clock", label: t("hours") },
  ];
  return (
    <section className="relative overflow-hidden">
      <Container className="relative grid gap-14 py-16 sm:py-24 lg:grid-cols-[1fr_1.35fr] lg:gap-20">
        <div className="flex flex-col gap-6">
          <Breadcrumbs page="contact" />
          <Eyebrow className="rise">{t("eyebrow")}</Eyebrow>
          <h1 className="display-lg rise text-navy" style={{ "--d": "80ms" } as React.CSSProperties}>
            {t("title")}
          </h1>
          <p className="rise text-lg leading-relaxed text-text-muted" style={{ "--d": "160ms" } as React.CSSProperties}>
            {t("lead")}
          </p>
          <ReplyClock t={demos.raw("reply") as never} />
          <div className="rise mt-4 flex flex-col gap-1" style={{ "--d": "240ms" } as React.CSSProperties}>
            <h2 className="eyebrow mb-3 text-text-muted">{t("detailsTitle")}</h2>
            {details.map((d) => (
              <div key={d.label} className="flex items-start justify-between gap-4 border-t border-border py-4">
                <span className="flex shrink-0 items-center gap-3 text-navy">
                  <Icon name={d.icon} className="size-5 text-accent" />
                  {d.label}
                </span>
                {d.value ? (
                  <span className="max-w-[16rem] text-end text-sm leading-relaxed text-text-muted">{d.value}</span>
                ) : (
                  <Tag tone="draft">{c("toBeConfirmed")}</Tag>
                )}
              </div>
            ))}
          </div>
          <div className="rise mt-2 rounded-2xl border border-border bg-surface p-6" style={{ "--d": "300ms" } as React.CSSProperties}>
            <h2 className="font-medium text-navy">{t("bookTitle")}</h2>
            <p className="mt-1.5 text-sm leading-relaxed text-text-muted">{t("bookBody")}</p>
            <ArrowLink href="/book-consultation" className="mt-4">
              {t("bookCta")}
            </ArrowLink>
          </div>
        </div>
        <div className="rise rounded-3xl border border-border bg-surface p-6 shadow-lift sm:p-10 lg:self-start" style={{ "--d": "200ms" } as React.CSSProperties}>
          <h2 className="mb-8 font-display text-3xl text-navy">{t("formTitle")}</h2>
          <EnquiryForm kind="contact" />
        </div>
      </Container>
    </section>
  );
}
