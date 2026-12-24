import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { DisableMfa, EnrolMfa, RecoveryCodes } from "./mfa-forms";
import { ChangePassword } from "./password-form";

export async function generateMetadata() {
  return { title: (await getTranslations("mfa"))("pageTitle") };
}

async function unusedRecoveryCodes(): Promise<number> {
  try {
    return (await api<{ remaining: number }>("/v1/me/mfa/recovery-codes")).remaining;
  } catch {
    return 0;
  }
}

async function Security({ searchParams }: { searchParams: PageProps<"/app/security">["searchParams"] }) {
  const t = await getTranslations("mfa");
  const tp = await getTranslations("password");
  const { recovered } = await searchParams;
  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.mfa.listFactors();
  const factor = data?.totp[0]; // verified authenticator-app factors only
  return (
    <div className="flex flex-col gap-8">
      <h1 className="font-display text-3xl text-navy">{t("pageTitle")}</h1>
      {recovered === "1" && !factor ? (
        <p role="note" className="rounded-md border border-accent/50 bg-surface px-4 py-3 text-sm">
          {t("recovered")}
        </p>
      ) : null}
      <section aria-labelledby="mfa" className="flex flex-col gap-4 rounded-2xl glass-card p-6">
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
          <>
            <div className="border-t border-border pt-4">
              <h3 id="codes" className="mb-1 font-medium">
                {t("codesTitle")}
              </h3>
              <p className="mb-3 max-w-2xl text-sm text-text-muted">{t("codesIntro")}</p>
              <RecoveryCodes remaining={await unusedRecoveryCodes()} />
            </div>
            <div className="border-t border-border pt-4">
              <h3 className="mb-2 font-medium">{t("turnOffTitle")}</h3>
              <DisableMfa factorId={factor.id} />
            </div>
          </>
        ) : (
          <EnrolMfa />
        )}
      </section>
      <section aria-labelledby="password" className="flex flex-col gap-4 rounded-2xl glass-card p-6">
        <div>
          <h2 id="password" className="text-lg font-medium">
            {tp("title")}
          </h2>
          <p className="mt-1 max-w-2xl text-sm text-text-muted">{tp("intro")}</p>
        </div>
        <ChangePassword />
      </section>
    </div>
  );
}

export default function SecurityPage({ searchParams }: PageProps<"/app/security">) {
  return (
    <Suspense fallback={<LoadingText />}>
      <Security searchParams={searchParams} />
    </Suspense>
  );
}
