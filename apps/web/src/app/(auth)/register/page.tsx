import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { signUp } from "../actions";
import { AuthForm } from "../auth-form";

export async function generateMetadata() {
  return { title: (await getTranslations("auth"))("registerTitle") };
}

async function RegisterForm({ searchParams }: { searchParams: PageProps<"/register">["searchParams"] }) {
  const { next } = await searchParams;
  return <AuthForm mode="register" action={signUp} next={typeof next === "string" ? next : undefined} />;
}

export default function RegisterPage({ searchParams }: PageProps<"/register">) {
  return (
    <Suspense fallback={<LoadingText />}>
      <RegisterForm searchParams={searchParams} />
    </Suspense>
  );
}
