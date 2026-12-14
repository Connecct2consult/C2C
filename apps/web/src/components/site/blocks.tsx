import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";
import { Icon } from "./icons";
import { ButtonLink, Container, Eyebrow } from "./ui";

/** Top banner for inner pages. */
export function PageHero({
  eyebrow,
  title,
  lead,
  actions,
  aside,
  breadcrumb,
}: {
  breadcrumb?: ReactNode;
  eyebrow: string;
  title: string;
  lead: string;
  actions?: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <section className="relative overflow-hidden border-b border-border">
      <div aria-hidden className="bg-grid pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_at_top_right,black_10%,transparent_65%)] opacity-60" />
      <div aria-hidden className="pointer-events-none absolute -top-40 right-[-10%] size-[42rem] rounded-full bg-accent/[0.07] blur-3xl" />
      <Container className="relative py-20 sm:py-28">
        <div className={`grid items-center gap-14 ${aside ? "lg:grid-cols-[1.15fr_1fr]" : ""}`}>
          <div className="flex max-w-3xl flex-col gap-6">
            {breadcrumb}
            <Eyebrow className="rise">{eyebrow}</Eyebrow>
            <h1 className="display-lg rise text-navy" style={{ "--d": "80ms" } as React.CSSProperties}>
              {title}
            </h1>
            <p className="rise max-w-2xl text-lg leading-relaxed text-text-muted sm:text-xl" style={{ "--d": "160ms" } as React.CSSProperties}>
              {lead}
            </p>
            {actions ? (
              <div className="rise mt-2 flex flex-wrap gap-3" style={{ "--d": "240ms" } as React.CSSProperties}>
                {actions}
              </div>
            ) : null}
          </div>
          {aside ? (
            <div className="rise" style={{ "--d": "300ms" } as React.CSSProperties}>
              {aside}
            </div>
          ) : null}
        </div>
      </Container>
    </section>
  );
}

/** Closing call to action used at the bottom of most pages. */
export async function CtaBand() {
  const t = await getTranslations("site.cta");
  return (
    <section className="py-20 sm:py-28">
      <Container>
        <div className="reveal relative overflow-hidden rounded-[2rem] bg-ink px-7 py-14 text-on-ink sm:px-14 sm:py-20">
          <div aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.15] [background-image:radial-gradient(circle_at_1px_1px,white_1px,transparent_0)] [background-size:28px_28px] [mask-image:linear-gradient(to_left,black,transparent_70%)]" />
          <div aria-hidden className="pointer-events-none absolute -right-24 -bottom-40 size-[30rem] rounded-full bg-[#2a56c6]/40 blur-3xl" />
          <div className="relative grid items-end gap-10 lg:grid-cols-[1.5fr_1fr]">
            <div className="flex flex-col gap-5">
              <p className="eyebrow text-on-ink-muted">{t("eyebrow")}</p>
              <h2 className="display-lg text-on-ink">{t("title")}</h2>
              <p className="max-w-xl text-lg leading-relaxed text-on-ink-muted">{t("body")}</p>
            </div>
            <div className="flex flex-wrap gap-3 lg:justify-end">
              <ButtonLink href="/book-consultation" variant="light" size="lg" arrow>
                {t("primary")}
              </ButtonLink>
              <ButtonLink href="/contact" variant="outlineLight" size="lg">
                {t("secondary")}
              </ButtonLink>
            </div>
          </div>
        </div>
      </Container>
    </section>
  );
}

/** Accessible FAQ using native disclosure (works without JavaScript). */
export function Faq({ title, items }: { title: string; items: { q: string; a: string }[] }) {
  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_1.6fr]">
      <h2 className="display-md reveal text-navy">{title}</h2>
      <div className="reveal divide-y divide-border border-y border-border">
        {items.map((item) => (
          <details key={item.q} className="group py-2 [&_summary::-webkit-details-marker]:hidden">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-6 py-4 text-lg font-medium text-navy">
              {item.q}
              <span className="inline-grid size-8 shrink-0 place-items-center rounded-full border border-border text-text-muted transition-transform duration-300 group-open:rotate-45">
                <Icon name="plus" className="size-4" />
              </span>
            </summary>
            <p className="max-w-2xl pb-5 leading-relaxed text-text-muted">{item.a}</p>
          </details>
        ))}
      </div>
    </div>
  );
}

/** Numbered process steps. */
export function Steps({ steps, columns = 4 }: { steps: { title: string; body: string }[]; columns?: 3 | 4 }) {
  return (
    <ol className={`grid gap-px overflow-hidden rounded-2xl border border-border bg-border sm:grid-cols-2 ${columns === 4 ? "lg:grid-cols-4" : "lg:grid-cols-3"}`}>
      {steps.map((step, i) => (
        <li key={step.title} className="reveal flex flex-col gap-3 bg-surface p-7">
          <span className="font-mono text-xs tracking-widest text-accent">{String(i + 1).padStart(2, "0")}</span>
          <h3 className="text-lg font-medium text-navy">{step.title}</h3>
          <p className="leading-relaxed text-text-muted">{step.body}</p>
        </li>
      ))}
    </ol>
  );
}
