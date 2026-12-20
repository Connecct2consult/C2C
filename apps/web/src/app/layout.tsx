import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { FirstVisitMotion } from "@/components/first-visit-motion";
import { textDirection } from "@/i18n/config";
import { siteUrl } from "@/lib/site/config";
import { isIndexable, isStaticSite } from "@/lib/site/static-site";
import { themeInitScript } from "@/lib/theme-script";
import "./globals.css";

// Geist for text and headings (headings are heavy and tight, as in the 2026 brochure).
const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("meta");
  return {
    metadataBase: new URL(siteUrl()),
    title: { default: t("title"), template: `%s · ${t("title")}` },
    description: t("description"),
    applicationName: t("title"),
    openGraph: { type: "website", siteName: t("title"), title: t("title"), description: t("description") },
    twitter: { card: "summary_large_image" },
    // GitHub Pages is public, and its robots.txt sits under /C2C/ where search engines don't look:
    // say "don't list this page" on every page until the founder approves indexing.
    ...(isStaticSite() && !isIndexable() ? { robots: { index: false, follow: false } } : {}),
  };
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f6f7fa" },
    { media: "(prefers-color-scheme: dark)", color: "#0b1426" },
  ],
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const locale = await getLocale();
  // Layout uses logical (start/end) utilities, so RTL locales flip without a rewrite (D-18).
  return (
    <html
      lang={locale}
      dir={textDirection(locale)}
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="flex min-h-full flex-col font-sans">
        <Suspense fallback={null}>
          <FirstVisitMotion />
        </Suspense>
        <NextIntlClientProvider>{children}</NextIntlClientProvider>
      </body>
    </html>
  );
}
