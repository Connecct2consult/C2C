"use client";

import Link from "next/link";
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
  return (
    <form action={formAction} className="flex flex-col gap-4" noValidate>
      <h1 className="text-xl font-semibold">{isLogin ? "Log in" : "Create your account"}</h1>
      {next ? <input type="hidden" name="next" value={next} /> : null}
      <Field label="Email" name="email" type="email" autoComplete="email" required error={state?.fieldErrors?.email} />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete={isLogin ? "current-password" : "new-password"}
        required
        minLength={8}
        error={state?.fieldErrors?.password}
      />
      <FormMessage state={state} />
      <SubmitButton pendingText={isLogin ? "Logging in…" : "Creating account…"}>
        {isLogin ? "Log in" : "Create account"}
      </SubmitButton>
      <p className="text-sm text-text-muted">
        {isLogin ? "New to Connect2Consult? " : "Already have an account? "}
        <Link className="text-accent underline-offset-2 hover:underline" href={isLogin ? "/register" : "/login"}>
          {isLogin ? "Create an account" : "Log in"}
        </Link>
      </p>
    </form>
  );
}
