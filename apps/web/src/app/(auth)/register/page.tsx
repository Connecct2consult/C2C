import { signUp } from "../actions";
import { AuthForm } from "../auth-form";

export const metadata = { title: "Create account" };

export default function RegisterPage() {
  return <AuthForm mode="register" action={signUp} />;
}
