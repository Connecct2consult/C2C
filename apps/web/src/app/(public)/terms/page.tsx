import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { LegalPage } from "@/components/site/legal-page";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.terms");
  return { title: t("metaTitle"), description: t("metaDescription"), alternates: { canonical: "/terms" } };
}

export default function TermsPage() {
  return <LegalPage ns="terms" />;
}
