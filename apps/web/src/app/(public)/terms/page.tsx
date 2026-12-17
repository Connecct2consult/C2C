import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { LegalPage } from "@/components/site/legal-page";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.terms");
  return pageMetadata({ path: "/terms", title: t("metaTitle"), description: t("metaDescription") });
}

export default function TermsPage() {
  return <LegalPage ns="terms" />;
}
