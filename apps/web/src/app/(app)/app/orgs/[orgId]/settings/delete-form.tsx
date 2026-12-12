"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage } from "@/components/forms";
import { useFormStatus } from "react-dom";
import { deleteOrg } from "../../../actions";

function DeleteButton() {
  const { pending } = useFormStatus();
  const t = useTranslations("settings");
  return (
    <button type="submit" disabled={pending} className="rounded-md bg-danger px-4 py-2 text-sm font-medium text-white disabled:opacity-60">
      {pending ? t("deleting") : t("deleteButton")}
    </button>
  );
}

export function DeleteForm({ orgId, name }: { orgId: string; name: string }) {
  const [state, action] = useActionState(deleteOrg.bind(null, orgId, name), undefined);
  const t = useTranslations("settings");
  return (
    <form action={action} className="flex flex-col gap-4 sm:max-w-lg" noValidate>
      <Field label={t("confirmLabel", { name })} name="confirm_name" autoComplete="off" required error={state?.fieldErrors?.confirm_name} />
      <FormMessage state={state} />
      <div>
        <DeleteButton />
      </div>
    </form>
  );
}
