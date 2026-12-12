import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { signIn } from "../actions";
import { AuthForm } from "../auth-form";
import { LoadingText } from "@/components/loading";

export async function generateMetadata() {
  return { title: (await getTranslations("auth"))("loginTitle") };
}

async function LoginForm({ searchParams }: { searchParams: PageProps<"/login">["searchParams"] }) {
  const { next } = await searchParams;
  return <AuthForm mode="login" action={signIn} next={typeof next === "string" ? next : undefined} />;
}

export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <Suspense fallback={<LoadingText />}>
      <LoginForm searchParams={searchParams} />
    </Suspense>
  );
}
