import { Suspense } from "react";
import { Wordmark } from "@/components/wordmark";
import { AcceptButton } from "./accept-button";

export const metadata = { title: "Accept invitation" };

async function Accept({ params }: { params: PageProps<"/invite/[token]">["params"] }) {
  const { token } = await params;
  return <AcceptButton token={token} />;
}

// Signed-out visitors are redirected to /login by proxy.ts and returned here afterwards.
export default function InvitePage({ params }: PageProps<"/invite/[token]">) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-8 px-6">
      <Wordmark />
      <div className="flex w-full max-w-sm flex-col gap-4 rounded-xl border border-border bg-surface p-6">
        <h1 className="text-xl font-semibold">You have been invited</h1>
        <p className="text-sm text-text-muted">The invitation must match the email address you are signed in with.</p>
        <Suspense fallback={null}>
          <Accept params={params} />
        </Suspense>
      </div>
    </div>
  );
}
