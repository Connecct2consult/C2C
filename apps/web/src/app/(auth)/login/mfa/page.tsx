import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { needsMfaStep } from "@/lib/mfa";
import { safeNextPath } from "@/lib/routes";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { signOut } from "../../actions";
import { MfaCodeForm, RecoveryForm } from "./code-form";

export async function generateMetadata() {
  return { title: (await getTranslations("mfa"))("verifyTitle") };
}

async function Step({ searchParams }: { searchParams: PageProps<"/login/mfa">["searchParams"] }) {
  const { next: raw } = await searchParams;
  const next = safeNextPath(typeof raw === "string" ? raw : undefined);
  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getUser();
  if (!data.user) redirect(`/login?next=${encodeURIComponent(next)}`);
  if (!(await needsMfaStep(supabase))) redirect(next); // already done, or not switched on
  const t = await getTranslations("mfa");
  return (
    <div className="flex flex-col gap-4">
      <MfaCodeForm next={next} />
      <RecoveryForm />
      <form action={signOut} className="border-t border-border pt-3 text-sm text-text-muted">
        {t("notYou", { email: data.user.email ?? "" })}{" "}
        <button type="submit" className="text-accent underline-offset-2 hover:underline">
          {(await getTranslations("common"))("logOut")}
        </button>
      </form>
    </div>
  );
}

export default function MfaStepPage({ searchParams }: PageProps<"/login/mfa">) {
  return (
    <Suspense fallback={<LoadingText />}>
      <Step searchParams={searchParams} />
    </Suspense>
  );
}
