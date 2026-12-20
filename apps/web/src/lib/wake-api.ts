import { apiBaseUrl } from "@/lib/env";

/** Free hosting puts the API to sleep after a quiet spell, and waking it takes many seconds. So the
 *  first visitor wakes it while the page loads or the password is typed, not afterwards. The
 *  readiness check also opens the API's database and Redis connections. */
export const WAKE_EVERY_MS = 5 * 60 * 1000;

let lastWake = -Infinity;

/** Resolves when the API answered; null when it was asked recently. Never throws. */
export function wakeApi(now = Date.now(), request: typeof fetch = fetch): Promise<void> | null {
  if (now - lastWake < WAKE_EVERY_MS) return null;
  lastWake = now;
  return (async () => {
    try {
      const res = await request(`${apiBaseUrl()}/health/ready`, { cache: "no-store", signal: AbortSignal.timeout(60_000) });
      await res.body?.cancel();
    } catch {
      // Only a head start: pages report a real failure themselves.
    }
  })();
}
