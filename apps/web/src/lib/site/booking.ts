/** Online booking calendar (backlog E3-7). The founder runs a self-hosted Cal booking page; its
 *  public link comes from CAL_BOOKING_URL (not a secret, but never hard-coded so it can change
 *  per environment). When it is unset or invalid, the booking page shows the request form only,
 *  which is what the review preview does: a calendar on localhost would not work for visitors. */
export type CalBooking = {
  /** Public booking page, e.g. http://localhost:3002/c2c/consultation, shown in an iframe and
   *  linked for a new tab. Cal's /embed view is not used: it stays hidden until Cal's embed.js runs
   *  on the parent page, which would need Cal's origin in our script-src. */
  pageUrl: string;
  /** Origin allowed in the frame-src security rule. */
  origin: string;
};

export function parseCalBookingUrl(raw: string | undefined): CalBooking | null {
  const value = (raw ?? "").trim();
  if (!value) return null;
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") return null;
  if (url.username || url.password) return null;
  // A booking link names a user and an event, e.g. /c2c/consultation.
  const path = url.pathname.replace(/\/+$/, "").replace(/\/embed$/, "");
  if (path === "") return null;
  return { pageUrl: `${url.origin}${path}${url.search}`, origin: url.origin };
}

export function calBooking(): CalBooking | null {
  return parseCalBookingUrl(process.env.CAL_BOOKING_URL);
}
