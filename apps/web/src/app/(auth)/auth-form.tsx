"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage, type FormState, SubmitButton } from "@/components/forms";

type Props = {
  mode: "login" | "register";
  action: (prev: FormState, formData: FormData) => Promise<FormState>;
  next?: string;
};

export function AuthForm({ mode, action, next }: Props) {
  const [state, formAction] = useActionState(action, undefined);
  const isLogin = mode === "login";
  const t = useTranslations("auth");
  const c = useTranslations("common");
  return (
    <form action={formAction} className="flex flex-col gap-4" noValidate>
      <h1 className="text-xl font-semibold">{isLogin ? t("loginTitle") : t("registerTitle")}</h1>
      {next ? <input type="hidden" name="next" value={next} /> : null}
      <Field label={c("email")} name="email" type="email" autoComplete="email" required error={state?.fieldErrors?.email} />
      <Field
        label={c("password")}
        name="password"
        type="password"
        autoComplete={isLogin ? "current-password" : "new-password"}
        required
        minLength={8}
        error={state?.fieldErrors?.password}
      />
      <FormMessage state={state} />
      <SubmitButton pendingText={isLogin ? t("loggingIn") : t("creatingAccount")}>
        {isLogin ? c("logIn") : c("createAccount")}
      </SubmitButton>
      <p className="text-sm text-text-muted">
        {isLogin ? t("newHere") : t("haveAccount")}{" "}
        <Link className="text-accent underline-offset-2 hover:underline" href={`${isLogin ? "/register" : "/login"}${next ? `?next=${encodeURIComponent(next)}` : ""}`}>
          {isLogin ? t("createAnAccount") : c("logIn")}
        </Link>
      </p>
    </form>
  );
}
