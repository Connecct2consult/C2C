import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site/seo";
import { getTranslations } from "next-intl/server";
import { LegalPage } from "@/components/site/legal-page";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.privacy");
  return pageMetadata({ path: "/privacy", title: t("metaTitle"), description: t("metaDescription") });
}

export default function PrivacyPage() {
  return <LegalPage ns="privacy" />;
}
