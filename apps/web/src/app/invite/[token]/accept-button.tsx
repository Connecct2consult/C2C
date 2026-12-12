"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { FormMessage, SubmitButton } from "@/components/forms";
import { acceptInvitation } from "../../(app)/app/actions";

export function AcceptButton({ token }: { token: string }) {
  const [state, action] = useActionState(async () => acceptInvitation(token), undefined);
  const t = useTranslations("invite");
  return (
    <form action={action} className="flex flex-col gap-3">
      <FormMessage state={state} />
      <SubmitButton pendingText={t("joining")}>{t("accept")}</SubmitButton>
    </form>
  );
}
