import Link from "next/link";
import { useTranslations } from "next-intl";
import { LOGO_MARK, LOGO_WORDMARK } from "./logo-paths";

/** The "2" logo mark alone (icons, small spaces). Decorative unless given a label. */
export function LogoMark({ className = "h-8 w-auto", label }: { className?: string; label?: string }) {
  return (
    <svg
      viewBox={`0 0 ${LOGO_MARK.width} ${LOGO_MARK.height}`}
      className={className}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
    >
      <path fill="var(--c2c-logo-ink)" fillRule="evenodd" d={LOGO_MARK.navy} />
      <path fill="var(--c2c-coral)" fillRule="evenodd" d={LOGO_MARK.coral} />
    </svg>
  );
}

/** CONNECT2CONSULT lettering alone. */
export function LogoWordmark({ className = "h-[0.72rem] w-auto" }: { className?: string }) {
  return (
    <svg viewBox={`0 0 ${LOGO_WORDMARK.width} ${LOGO_WORDMARK.height}`} className={className} aria-hidden focusable="false">
      <path fill="var(--c2c-logo-ink)" fillRule="evenodd" d={LOGO_WORDMARK.navy} />
      <path fill="var(--c2c-coral)" fillRule="evenodd" d={LOGO_WORDMARK.coral} />
    </svg>
  );
}

/** The Connect2Consult logo (mark + lettering) as a home link. Used in every header and footer. */
/** `compact`: on phones show only the mark, for crowded bars (the link keeps its accessible name). */
export function Wordmark({ href = "/", compact = false }: { href?: string; compact?: boolean }) {
  const t = useTranslations("common");
  return (
    <Link
      href={href}
      className="inline-flex shrink-0 items-center gap-2.5 transition-opacity hover:opacity-80"
      aria-label={t("homeLabel")}
    >
      <LogoMark className="h-8 w-auto" />
      <LogoWordmark className={compact ? "h-[0.7rem] w-auto max-sm:hidden" : "h-[0.7rem] w-auto"} />
    </Link>
  );
}
