import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { isKind, kindDef } from "@/lib/business";
import { RecordForm } from "../record-form";
import { linkOptions, pageContext } from "../shared";

type Props = PageProps<"/app/orgs/[orgId]/[kind]/new">;

export async function generateMetadata({ params }: Props) {
  const { kind } = await params;
  return { title: isKind(kind) ? (await getTranslations("business"))(`kinds.${kind}.new`) : undefined };
}

async function NewRecord({ params }: Pick<Props, "params">) {
  const { orgId, kind: rawKind } = await params;
  const { kind, perms } = await pageContext(orgId, rawKind);
  if (!perms.has("business.write")) notFound();
  const def = kindDef(kind);
  const t = await getTranslations("business");
  const values = Object.fromEntries(def.fields.map((f) => [f.name, f.initial ?? null]));
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t(`kinds.${kind}.new`)}</h1>
      <section className="rounded-lg border border-border bg-surface p-6">
        <RecordForm
          orgId={orgId}
          kind={kind}
          recordId={null}
          fields={def.fields}
          values={values}
          linkOptions={await linkOptions(orgId, def.fields)}
          submitLabel={t("ui.create")}
        />
      </section>
    </div>
  );
}

export default function NewRecordPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="business.ui" k="loading" />}>
      <NewRecord params={params} />
    </Suspense>
  );
}
