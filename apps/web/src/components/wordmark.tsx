import Link from "next/link";
import { useTranslations } from "next-intl";

/** PLACEHOLDER text wordmark. No approved C2C logo exists yet (DECISION_LOG D-12); replace with the
 *  supplied SVG (and the white dark-mode variant) when available. */
export function Wordmark({ href = "/" }: { href?: string }) {
  const t = useTranslations("common");
  return (
    <Link
      href={href}
      className="text-[1.15rem] font-semibold tracking-[-0.02em] text-navy transition-opacity hover:opacity-80"
      aria-label={t("homeLabel")}
    >
      Connect<span className="text-accent">2</span>Consult
    </Link>
  );
}
