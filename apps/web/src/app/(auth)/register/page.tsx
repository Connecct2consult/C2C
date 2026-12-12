import { getTranslations } from "next-intl/server";
import { signUp } from "../actions";
import { AuthForm } from "../auth-form";

export async function generateMetadata() {
  return { title: (await getTranslations("auth"))("registerTitle") };
}

export default function RegisterPage() {
  return <AuthForm mode="register" action={signUp} />;
}
