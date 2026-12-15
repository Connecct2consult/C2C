import type { ReactNode } from "react";
import { Icon } from "./icons";
import { ButtonLink, CheckList, Tag } from "./ui";

/** Shapes of the pricing catalogue in messages/en.json (site.pricing). Prices are display strings
 *  copied from the founder's 2026 brochure ("From $499/mo", "$399 + fees"), so nothing is computed. */
export type Package = { key?: string; name: string; price: string; period?: string; popular?: boolean; tagline: string; features: string[] };
export type PriceItem = { name: string; price: string };
export type PriceGroup = { title?: string; body?: string; items: PriceItem[] };
export type PriceArea = {
  key: string;
  number: string;
  nav: string;
  eyebrow: string;
  title: string;
  lead?: string;
  packages?: Package[];
  lists: PriceGroup[];
  note?: { title: string; body: string };
};

/** A plan or package card: name, headline price, who it is for, what is included. */
export function PackageCard({
  pkg,
  popularLabel,
  note,
  cta,
}: {
  pkg: Package;
  popularLabel: string;
  note?: string;
  cta?: { href: string; label: string };
}) {
  return (
    <div
      className={`reveal relative flex flex-col rounded-3xl border bg-surface p-7 sm:p-8 ${
        pkg.popular ? "border-coral/45 shadow-lift ring-1 ring-coral/20" : "border-border"
      }`}
    >
      <div className="flex min-h-7 items-center justify-between gap-3">
        <h3 className="text-[0.8rem] font-semibold tracking-[0.16em] text-navy uppercase">{pkg.name}</h3>
        {pkg.popular ? <Tag tone="accent">{popularLabel}</Tag> : null}
      </div>
      <p className="mt-5 flex flex-wrap items-baseline gap-x-1.5 gap-y-1">
        <span className="font-display text-[2.1rem] leading-none text-navy sm:text-[2.4rem]">{pkg.price}</span>
        {pkg.period ? <span className="text-text-muted">{pkg.period}</span> : null}
      </p>
      {note ? <p className="mt-2 text-sm text-text-muted">{note}</p> : null}
      <p className="mt-3 text-[0.95rem] leading-relaxed text-text-muted">{pkg.tagline}</p>
      <CheckList items={pkg.features} className="mt-6 border-t border-border pt-6" />
      {cta ? (
        <div className="mt-auto pt-8">
          <ButtonLink href={cta.href} variant={pkg.popular ? "primary" : "secondary"} arrow={pkg.popular} className="w-full">
            {cta.label}
          </ButtonLink>
        </div>
      ) : null}
    </div>
  );
}

/** A list of services with their starting prices, two columns on wider screens. */
export function PriceList({ group }: { group: PriceGroup }) {
  const head = group.title || group.body;
  return (
    <div className="reveal rounded-3xl border border-border bg-surface p-6 sm:p-8">
      {group.title ? <h3 className="text-lg font-semibold text-navy">{group.title}</h3> : null}
      {group.body ? <p className="mt-2 max-w-2xl leading-relaxed text-text-muted">{group.body}</p> : null}
      <dl className={`grid sm:grid-cols-2 sm:gap-x-10 ${head ? "mt-5" : ""}`}>
        {group.items.map((item) => (
          <div
            key={item.name}
            className="flex items-baseline justify-between gap-5 border-t border-border py-3.5 first:border-t-0 sm:[&:nth-child(2)]:border-t-0"
          >
            <dt className="min-w-0 text-[0.95rem] text-text">{item.name}</dt>
            <dd className="max-w-[55%] text-end text-[0.95rem] font-semibold text-accent tabular-nums">{item.price}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** Soft coral panel for the new-client offer (free assessment + credit). */
export function OfferBanner({ title, body, action }: { title: string; body: string; action?: ReactNode }) {
  return (
    <div className="reveal flex flex-col gap-6 rounded-3xl border border-coral/25 bg-coral/[0.07] p-7 sm:flex-row sm:items-center sm:justify-between sm:p-9">
      <div className="flex items-start gap-5">
        <span className="inline-grid size-12 shrink-0 place-items-center rounded-2xl bg-surface text-accent shadow-soft">
          <Icon name="spark" className="size-6" />
        </span>
        <div className="flex flex-col gap-1.5">
          <p className="eyebrow text-accent">{title}</p>
          <p className="max-w-xl text-lg leading-snug font-medium text-navy">{body}</p>
        </div>
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}
