import { getRequestConfig } from "next-intl/server";
import { defaultLocale } from "./config";

// Single locale for now: resolved statically, so pages stay prerenderable (Cache Components).
// When more locales ship, resolve from the URL segment or the user's saved locale here.
export default getRequestConfig(async () => ({
  locale: defaultLocale,
  messages: (await import(`../../messages/${defaultLocale}.json`)).default,
  timeZone: "UTC",
}));
