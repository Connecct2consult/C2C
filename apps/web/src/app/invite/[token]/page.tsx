import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { Wordmark } from "@/components/wordmark";
import { AcceptButton } from "./accept-button";

export async function generateMetadata() {
  return { title: (await getTranslations("invite"))("accept") };
}

async function Accept({ params }: { params: PageProps<"/invite/[token]">["params"] }) {
  const { token } = await params;
  return <AcceptButton token={token} />;
}

// Signed-out visitors are redirected to /login by proxy.ts and returned here afterwards.
export default async function InvitePage({ params }: PageProps<"/invite/[token]">) {
  const t = await getTranslations("invite");
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-8 px-6">
      <Wordmark />
      <div className="flex w-full max-w-sm flex-col gap-4 rounded-xl border border-border bg-surface p-6">
        <h1 className="text-xl font-semibold">{t("title")}</h1>
        <p className="text-sm text-text-muted">{t("hint")}</p>
        <Suspense fallback={null}>
          <Accept params={params} />
        </Suspense>
      </div>
    </div>
  );
}
