import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Icon } from "@/components/site/icons";
import { CheckList } from "@/components/site/ui";
import { Wordmark } from "@/components/wordmark";

export default async function AuthLayout({ children }: LayoutProps<"/">) {
  const t = await getTranslations("site.authPanel");
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      {/* Brand panel (large screens) */}
      <aside className="relative hidden overflow-hidden bg-ink p-12 text-on-ink lg:flex lg:flex-col lg:justify-between">
        <div aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.12] [background-image:radial-gradient(circle_at_1px_1px,white_1px,transparent_0)] [background-size:28px_28px] [mask-image:linear-gradient(to_bottom,black,transparent_80%)]" />
        <div aria-hidden className="pointer-events-none absolute -right-40 -bottom-40 size-[36rem] rounded-full bg-[#2a56c6]/35 blur-3xl" />
        <Link href="/" className="relative text-lg font-semibold tracking-tight text-on-ink">
          Connect<span className="text-[#a7c0ff]">2</span>Consult
        </Link>
        <div className="relative flex max-w-md flex-col gap-6">
          <p className="eyebrow text-on-ink-muted">{t("eyebrow")}</p>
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
