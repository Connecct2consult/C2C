import { getTranslations } from "next-intl/server";
import { Breadcrumbs } from "./breadcrumbs";
import { Icon } from "./icons";
import { Container, Eyebrow } from "./ui";

type LegalSection = { id: string; title: string; body: string[] };

/** Shared layout for Privacy and Terms: title, draft warning, sticky contents, prose. */
export async function LegalPage({ ns }: { ns: "privacy" | "terms" }) {
  const t = await getTranslations(`site.${ns}`);
  const l = await getTranslations("site.legal");
  const sections = t.raw("sections") as LegalSection[];
  return (
    <Container className="py-16 sm:py-24">
      <div className="mx-auto max-w-5xl">
        <div className="mb-6">
          <Breadcrumbs page={ns} />
        </div>
        <Eyebrow className="rise">{l("updated")}</Eyebrow>
        <h1 className="display-lg rise mt-5 text-navy">{t("title")}</h1>
        <p className="rise mt-4 text-lg text-text-muted">{t("lead")}</p>
        <div role="note" className="rise mt-10 flex gap-4 rounded-2xl border border-dashed border-amber-600/40 bg-amber-50 p-5 text-amber-900 dark:border-amber-400/30 dark:bg-amber-400/10 dark:text-amber-200">
          <Icon name="scale" className="mt-0.5 size-5" />
          <div className="flex flex-col gap-1">
            <p className="font-medium">{l("draftTitle")}</p>
            <p className="text-sm leading-relaxed opacity-90">{l("draftBody")}</p>
          </div>
        </div>
        <div className="mt-14 grid gap-12 lg:grid-cols-[14rem_1fr]">
          <nav aria-label={l("contents")} className="lg:sticky lg:top-28 lg:self-start">
            <p className="eyebrow mb-4 text-text-muted">{l("contents")}</p>
            <ol className="grid gap-2 border-s border-border">
              {sections.map((s) => (
                <li key={s.id}>
                  <a href={`#${s.id}`} className="-ms-px block border-s border-transparent ps-4 text-sm text-text-muted transition-colors hover:border-accent hover:text-navy">
                    {s.title}
                  </a>
                </li>
              ))}
            </ol>
          </nav>
          <article className="prose-c2c max-w-2xl">
            {sections.map((s) => (
              <section key={s.id} id={s.id} className="scroll-mt-28 first:[&>h2]:mt-0">
                <h2>{s.title}</h2>
                {s.body.map((p) => (
                  <p key={p}>{p}</p>
                ))}
              </section>
            ))}
          </article>
        </div>
      </div>
    </Container>
  );
}
