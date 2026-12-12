import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { themeInitScript } from "@/lib/theme-script";
import "./globals.css";

// Placeholder typeface until the brand typeface is approved (DECISION_LOG D-12).
const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "Connect2Consult", template: "%s · Connect2Consult" },
  description: "AI-native business consulting, financial management and operations platform.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  // lang/dir are fixed to English/LTR until i18n lands; layout uses logical (start/end) utilities
  // so Arabic RTL will not need a rewrite (DECISION_LOG D-18).
  return (
    <html lang="en" dir="ltr" suppressHydrationWarning className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="flex min-h-full flex-col font-sans">{children}</body>
    </html>
  );
}
