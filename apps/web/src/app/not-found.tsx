import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { ButtonLink } from "@/components/site/ui";
import { Wordmark } from "@/components/wordmark";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("site.notFound");
  return { title: t("metaTitle"), robots: { index: false } };
}

export default async function NotFound() {
  const t = await getTranslations("site.notFound");
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center gap-10 overflow-hidden px-6 text-center">
      <div aria-hidden className="bg-grid pointer-events-none absolute inset-0 opacity-60 [mask-image:radial-gradient(ellipse_at_center,black_10%,transparent_65%)]" />
      <div className="relative">
        <Wordmark />
      </div>
      <div className="relative flex flex-col items-center gap-5">
        <p className="font-display text-[7rem] leading-none text-accent/80 sm:text-[9rem]">{t("code")}</p>
        <h1 className="display-md text-navy">{t("title")}</h1>
        <p className="max-w-md text-lg text-text-muted">{t("body")}</p>
      </div>
      <div className="relative flex flex-wrap justify-center gap-3">
        <ButtonLink href="/" size="lg" arrow>
          {t("home")}
        </ButtonLink>
        <ButtonLink href="/contact" variant="secondary" size="lg">
          {t("contact")}
        </ButtonLink>
      </div>
    </div>
  );
}
