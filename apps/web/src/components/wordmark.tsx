import Link from "next/link";

/** PLACEHOLDER text wordmark. No approved C2C logo exists yet (DECISION_LOG D-12); replace with the
 *  supplied SVG (and the white dark-mode variant) when available. */
export function Wordmark({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="text-lg font-semibold tracking-tight text-navy" aria-label="Connect2Consult home">
      Connect<span className="text-accent">2</span>Consult
    </Link>
  );
}
