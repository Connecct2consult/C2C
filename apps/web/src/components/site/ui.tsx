import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";
import { Icon, type IconName } from "./icons";

/* Website building blocks. Every page composes these so spacing, type and motion stay consistent
   (docs/DESIGN_SYSTEM.md). */

export function Container({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`mx-auto w-full max-w-[1200px] px-5 sm:px-8 ${className}`}>{children}</div>;
}

type Tone = "plain" | "muted" | "ink";
const TONES: Record<Tone, string> = {
  plain: "",
  muted: "border-y border-border bg-surface",
  ink: "bg-ink text-on-ink",
};

export function Section({
  children,
  tone = "plain",
  id,
  className = "",
}: {
  children: ReactNode;
  tone?: Tone;
  id?: string;
  className?: string;
}) {
  return (
    <section id={id} className={`py-20 sm:py-28 ${TONES[tone]} ${className}`}>
      <Container>{children}</Container>
    </section>
  );
}

export function Eyebrow({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <p className={`eyebrow flex items-center gap-2.5 text-accent ${className}`}>
      <span aria-hidden className="h-px w-6 bg-current opacity-60" />
      {children}
    </p>
  );
}

export function SectionHeader({
  eyebrow,
  title,
  lead,
  align = "start",
  action,
}: {
  eyebrow?: string;
  title: string;
  lead?: string;
  align?: "start" | "center";
  action?: ReactNode;
}) {
  const centered = align === "center";
  return (
    <div
      className={`reveal mb-12 flex flex-col gap-6 sm:mb-16 ${
        centered ? "items-center text-center" : "lg:flex-row lg:items-end lg:justify-between"
      }`}
    >
      <div className={`flex max-w-2xl flex-col gap-4 ${centered ? "items-center" : ""}`}>
        {eyebrow ? <Eyebrow>{eyebrow}</Eyebrow> : null}
        <h2 className="display-md text-navy">{title}</h2>
        {lead ? <p className="text-lg leading-relaxed text-text-muted">{lead}</p> : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "light" | "outlineLight";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-navy text-bg shadow-soft hover:shadow-lift hover:-translate-y-px",
  secondary: "border border-border-strong bg-surface text-navy hover:border-navy/40 hover:bg-surface-muted",
  ghost: "text-navy hover:bg-surface-muted",
  light: "bg-white text-[#142b50] hover:-translate-y-px hover:shadow-lift",
  outlineLight: "border border-white/25 text-on-ink hover:border-white/50 hover:bg-white/5",
};

export function buttonClass(variant: Variant = "primary", size: "md" | "lg" = "md") {
  const sizing = size === "lg" ? "h-12 px-6 text-[0.95rem]" : "h-10 px-4.5 text-sm";
  return `group inline-flex items-center justify-center gap-2 rounded-full font-medium whitespace-nowrap transition-all duration-200 ease-out focus-visible:outline-offset-4 ${sizing} ${VARIANTS[variant]}`;
}

export function ButtonLink({
  href,
  children,
  variant = "primary",
  size = "md",
  arrow = false,
  className = "",
  ...rest
}: {
  href: string;
  children: ReactNode;
  variant?: Variant;
  size?: "md" | "lg";
  arrow?: boolean;
  className?: string;
} & Omit<ComponentProps<typeof Link>, "href" | "className">) {
  return (
    <Link href={href} className={`${buttonClass(variant, size)} ${className}`} {...rest}>
      {children}
      {arrow ? (
        <Icon name="arrowRight" className="size-4 transition-transform duration-200 group-hover:translate-x-0.5" />
      ) : null}
    </Link>
  );
}

/** Text link with a sliding arrow. */
export function ArrowLink({ href, children, className = "" }: { href: string; children: ReactNode; className?: string }) {
  return (
    <Link
      href={href}
      className={`group inline-flex items-center gap-1.5 text-sm font-medium text-accent transition-colors hover:text-accent-hover ${className}`}
    >
      {children}
      <Icon name="arrowRight" className="size-4 transition-transform duration-200 group-hover:translate-x-1" />
    </Link>
  );
}

export function IconBadge({ name, className = "" }: { name: IconName; className?: string }) {
  return (
    <span
      className={`inline-grid size-11 place-items-center rounded-xl border border-border bg-surface-muted text-accent ${className}`}
    >
      <Icon name={name} className="size-5" />
    </span>
  );
}

export function Card({
  children,
  className = "",
  interactive = false,
}: {
  children: ReactNode;
  className?: string;
  interactive?: boolean;
}) {
  return (
    <div
      className={`relative flex flex-col rounded-3xl border border-border bg-surface p-7 ${
        interactive
          ? "transition-all duration-300 ease-out hover:-translate-y-1 hover:border-border-strong hover:shadow-lift"
          : ""
      } ${className}`}
    >
      {children}
    </div>
  );
}

export function CheckList({ items, className = "", tone = "default" }: { items: string[]; className?: string; tone?: "default" | "ink" }) {
  return (
    <ul className={`grid gap-2.5 ${className}`}>
      {items.map((item) => (
        <li key={item} className="flex items-start gap-3 text-[0.95rem] leading-snug">
          <span
            className={`mt-0.5 inline-grid size-5 shrink-0 place-items-center rounded-full ${
              tone === "ink" ? "bg-white/10 text-on-ink" : "bg-accent-soft text-accent"
            }`}
          >
            <Icon name="check" className="size-3" strokeWidth={2.2} />
          </span>
          <span className={tone === "ink" ? "text-on-ink-muted" : "text-text"}>{item}</span>
        </li>
      ))}
    </ul>
  );
}

/** Small mono label used for drafts, stages and status. */
export function Tag({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "accent" | "draft" }) {
  const t = {
    neutral: "border-border bg-surface-muted text-text-muted",
    accent: "border-accent/25 bg-accent-soft text-accent",
    draft: "border-dashed border-amber-600/50 bg-amber-50 text-amber-800 dark:border-amber-400/40 dark:bg-amber-400/10 dark:text-amber-300",
  }[tone];
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono whitespace-nowrap text-[0.7rem] tracking-wide uppercase ${t}`}>
      {children}
    </span>
  );
}
