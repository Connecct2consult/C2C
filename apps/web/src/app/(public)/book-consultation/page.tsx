import { Breadcrumbs } from "@/components/site/breadcrumbs";
import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { EnquiryForm } from "@/components/site/enquiry-form";
import { Icon } from "@/components/site/icons";
import { calBooking } from "@/lib/site/booking";
import { Container, Eyebrow } from "@/components/site/ui";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.book");
  return pageMetadata({ path: "/book-consultation", title: t("metaTitle"), description: t("metaDescription") });
}

/** Booking (backlog E3-7): the founder's Cal calendar when CAL_BOOKING_URL is set, with the request
 *  form kept underneath as a fallback; the request form alone when it is not (e.g. the preview). */
export default async function BookConsultationPage() {
  const t = await getTranslations("site.book");
  const cal = calBooking();
  const next = t.raw(cal ? "nextCal" : "next") as { title: string; body: string }[];
  return (
    <section className="relative overflow-hidden">
      <div aria-hidden className="pointer-events-none absolute -top-40 left-[-10%] size-[40rem] rounded-full bg-accent/[0.07] blur-3xl" />
      <Container className="relative grid gap-14 py-16 sm:py-24 lg:grid-cols-[1fr_1.35fr] lg:gap-20">
        <div className="flex flex-col gap-6 lg:sticky lg:top-28 lg:self-start">
          <Breadcrumbs page="book" />
          <Eyebrow className="rise">{t("eyebrow")}</Eyebrow>
          <h1 className="display-lg rise text-navy" style={{ "--d": "80ms" } as React.CSSProperties}>
            {t("title")}
          </h1>
          <p className="rise text-lg leading-relaxed text-text-muted" style={{ "--d": "160ms" } as React.CSSProperties}>
            {t(cal ? "leadCal" : "lead")}
          </p>
          <div className="rise mt-4" style={{ "--d": "240ms" } as React.CSSProperties}>
            <h2 className="eyebrow mb-5 text-text-muted">{t("nextTitle")}</h2>
            <ol className="flex flex-col">
              {next.map((s, i) => (
                <li key={s.title} className="relative flex gap-4 pb-7 last:pb-0">
                  {i < next.length - 1 ? <span aria-hidden className="absolute top-9 bottom-0 left-[1.0625rem] w-px bg-border" /> : null}
                  <span className="inline-grid size-[2.125rem] shrink-0 place-items-center rounded-full border border-border bg-surface font-mono text-xs text-accent">
                    {i + 1}
                  </span>
                  <div className="flex flex-col gap-1 pt-1">
                    <h3 className="font-medium text-navy">{s.title}</h3>
                    <p className="text-sm leading-relaxed text-text-muted">{s.body}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
          <p className="rise mt-2 flex items-start gap-2.5 text-sm text-text-muted" style={{ "--d": "300ms" } as React.CSSProperties}>
            <Icon name="lock" className="mt-0.5 size-4 text-accent" />
            {t("assurance")}
          </p>
        </div>
        {cal ? (
          <div className="rise flex flex-col gap-6 lg:self-start" style={{ "--d": "200ms" } as React.CSSProperties}>
            <div className="rounded-3xl border border-border bg-surface p-4 shadow-lift sm:p-6">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3 px-2 pt-2">
                <div className="flex items-center gap-3">
                  <span className="inline-grid size-10 place-items-center rounded-xl bg-accent-soft text-accent">
                    <Icon name="calendar" />
                  </span>
                  <h2 className="font-display text-3xl text-navy">{t("calTitle")}</h2>
                </div>
                <a href={cal.pageUrl} target="_blank" rel="noopener noreferrer" className="text-sm font-medium text-accent underline-offset-4 hover:underline">
                  {t("calOpen")}
                </a>
              </div>
              <iframe
                src={cal.pageUrl}
                title={t("calFrameTitle")}
                loading="lazy"
                referrerPolicy="strict-origin-when-cross-origin"
                className="block h-[44rem] w-full rounded-2xl border border-border bg-surface"
              />
            </div>
            <details className="group rounded-3xl border border-border bg-surface p-6 sm:p-8">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-display text-xl text-navy">
                {t("fallbackTitle")}
                <Icon name="chevronDown" className="size-5 shrink-0 text-text-muted transition-transform group-open:rotate-180" />
              </summary>
              <p className="mt-3 mb-6 text-sm leading-relaxed text-text-muted">{t("fallbackLead")}</p>
              <EnquiryForm kind="consultation" />
            </details>
          </div>
        ) : (
          <div className="rise rounded-3xl border border-border bg-surface p-6 shadow-lift sm:p-10 lg:self-start" style={{ "--d": "200ms" } as React.CSSProperties}>
            <div className="mb-8 flex items-center gap-3">
              <span className="inline-grid size-10 place-items-center rounded-xl bg-accent-soft text-accent">
                <Icon name="calendar" />
              </span>
              <h2 className="font-display text-3xl text-navy">{t("formTitle")}</h2>
            </div>
            <EnquiryForm kind="consultation" />
          </div>
        )}
      </Container>
    </section>
  );
}
