"use client";

import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useActionState } from "react";
import { FormMessage, SubmitButton } from "@/components/forms";
import type { FormState } from "@/components/forms";
import { retryTask } from "../actions";

/** "Try again" for a failed task: it continues from the step that failed. */
export function RetryButton({ orgId, taskId }: { orgId: string; taskId: string }) {
  const t = useTranslations("command");
  const router = useRouter();
  const [state, action] = useActionState(async (): Promise<FormState> => {
    const result = await retryTask(orgId, taskId);
    if (!result?.error) router.refresh();
    return result;
  }, undefined);
  return (
    <form action={action} className="flex flex-col gap-2">
      <div>
        <SubmitButton pendingText={t("retrying")}>{t("retry")}</SubmitButton>
      </div>
      <FormMessage state={state} />
    </form>
  );
}
