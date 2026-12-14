/** Review-preview mode (a shared link before launch). Turned on only by settings on the host:
 *  PREVIEW_MODE=true            forms say "not connected yet"; no sign-in calls to Supabase.
 *  PREVIEW_PASSWORD=<secret>    every page asks for this password first (any user name).
 *  Both are unset on a laptop and in production, so nothing changes there. */

export function isPreviewMode(): boolean {
  return process.env.PREVIEW_MODE === "true";
}

/** Same-length, same-time comparison so the password can't be guessed from response timing. */
function safeEqual(a: string, b: string): boolean {
  const len = Math.max(a.length, b.length);
  let diff = a.length ^ b.length;
  for (let i = 0; i < len; i++) diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return diff === 0;
}

/** True when no preview password is set, or the browser's Basic sign-in header carries it. */
export function previewPasswordOk(authorization: string | null, password = process.env.PREVIEW_PASSWORD): boolean {
  if (!password) return true;
  if (!authorization?.startsWith("Basic ")) return false;
  let decoded: string;
  try {
    decoded = atob(authorization.slice(6).trim());
  } catch {
    return false;
  }
  const colon = decoded.indexOf(":");
  return colon >= 0 && safeEqual(decoded.slice(colon + 1), password);
}
