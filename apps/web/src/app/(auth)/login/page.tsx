import { Suspense } from "react";
import { signIn } from "../actions";
import { AuthForm } from "../auth-form";

export const metadata = { title: "Log in" };

async function LoginForm({ searchParams }: { searchParams: PageProps<"/login">["searchParams"] }) {
  const { next } = await searchParams;
  return <AuthForm mode="login" action={signIn} next={typeof next === "string" ? next : undefined} />;
}

export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <Suspense fallback={<p className="text-sm text-text-muted">Loading…</p>}>
      <LoginForm searchParams={searchParams} />
    </Suspense>
  );
}
