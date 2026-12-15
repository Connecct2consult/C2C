import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Icon } from "@/components/site/icons";
import { CheckList } from "@/components/site/ui";
import { LogoMark, LogoWordmark, Wordmark } from "@/components/wordmark";
import { Waves } from "@/components/site/waves";

export default async function AuthLayout({ children }: LayoutProps<"/">) {
  const t = await getTranslations("site.authPanel");
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      {/* Brand panel (large screens) */}
      <aside className="relative hidden overflow-hidden bg-ink p-12 text-on-ink lg:flex lg:flex-col lg:justify-between">
        <Waves tone="ink" />
        <Link href="/" className="relative inline-flex items-center gap-2.5 [--c2c-logo-ink:#eef1f6]" aria-label="Connect2Consult">
          <LogoMark className="h-9 w-auto" />
          <LogoWordmark className="h-[0.72rem] w-auto" />
        </Link>
        <div className="relative flex max-w-md flex-col gap-6">
          <p className="eyebrow text-on-ink-accent">{t("eyebrow")}</p>
          <h2 className="display-md text-on-ink">{t("title")}</h2>
          <CheckList items={t.raw("points") as string[]} tone="ink" />
        </div>
        <Link href="/" className="relative inline-flex items-center gap-2 text-sm text-on-ink-muted hover:text-on-ink">
          <Icon name="arrowRight" className="size-4 rotate-180" />
          {t("back")}
        </Link>
      </aside>

      {/* Form */}
      <div className="flex flex-col items-center justify-center gap-8 px-6 py-12">
        <div className="lg:hidden">
          <Wordmark />
        </div>
        <div className="rise w-full max-w-sm rounded-2xl border border-border bg-surface p-7 shadow-lift">{children}</div>
        <Link href="/" className="inline-flex items-center gap-2 text-sm text-text-muted hover:text-navy lg:hidden">
          <Icon name="arrowRight" className="size-4 rotate-180" />
          {t("back")}
        </Link>
      </div>
    </div>
  );
}
