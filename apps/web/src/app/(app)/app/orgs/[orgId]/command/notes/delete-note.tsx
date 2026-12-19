"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { useFormStatus } from "react-dom";
import { FormMessage, type FormState } from "@/components/forms";
import { deleteNote } from "../actions";

function Button() {
  const t = useTranslations("command.notes");
  const { pending } = useFormStatus();
  return (
    <button
      type="submit"
      disabled={pending}
      className="rounded-full border border-border-strong px-3 py-1 text-xs text-text-muted transition-colors hover:border-danger hover:text-danger disabled:opacity-60"
    >
      {pending ? t("removing") : t("remove")}
    </button>
  );
}

/** Removes one note; the page refreshes itself after a successful removal. */
export function DeleteNote({ orgId, noteId }: { orgId: string; noteId: string }) {
  const [state, action] = useActionState(async (): Promise<FormState> => deleteNote(orgId, noteId), undefined);
  return (
    <form action={action} className="flex flex-col items-end gap-1">
      <Button />
      <FormMessage state={state} />
    </form>
  );
}
