/** Paths that need a signed-in user. The backend still authorises every request itself:
 *  this is only an optimistic redirect, never the security boundary. */
const PROTECTED_PREFIXES = ["/app", "/invite"];

export function isProtectedPath(pathname: string): boolean {
  return PROTECTED_PREFIXES.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/** Only allow same-site relative redirect targets (prevents open redirects via ?next=). */
export function safeNextPath(next: string | null | undefined, fallback = "/app"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  return next;
}
