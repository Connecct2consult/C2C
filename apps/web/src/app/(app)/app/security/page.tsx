import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { DisableMfa, EnrolMfa } from "./mfa-forms";

export async function generateMetadata() {
  return { title: (await getTranslations("mfa"))("pageTitle") };
}

async function Security() {
  const t = await getTranslations("mfa");
  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.mfa.listFactors();
  const factor = data?.totp[0]; // verified authenticator-app factors only
  return (
    <div className="flex flex-col gap-8">
      <h1 className="text-2xl font-semibold">{t("pageTitle")}</h1>
      <section aria-labelledby="mfa" className="flex flex-col gap-4 rounded-lg border border-border bg-surface p-6">
        <div>
          <h2 id="mfa" className="text-lg font-medium">
            {t("title")}
          </h2>
          <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
        </div>
        <p role="status" className={`text-sm font-medium ${factor ? "text-success" : "text-text-muted"}`}>
          {factor ? t("statusOn") : t("statusOff")}
        </p>
        {factor ? (
          <div className="border-t border-border pt-4">
            <h3 className="mb-2 font-medium">{t("turnOffTitle")}</h3>
            <DisableMfa factorId={factor.id} />
          </div>
        ) : (
          <EnrolMfa />
        )}
      </section>
    </div>
  );
}

export default function SecurityPage() {
  return (
    <Suspense fallback={<LoadingText />}>
      <Security />
    </Suspense>
  );
}
