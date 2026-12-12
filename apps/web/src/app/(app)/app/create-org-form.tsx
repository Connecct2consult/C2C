"use client";

import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { createOrg } from "./actions";

export function CreateOrgForm() {
  const [state, action] = useActionState(createOrg, undefined);
  return (
    <form action={action} className="flex max-w-md flex-col gap-4" noValidate>
      <Field label="Organization name" name="name" required minLength={2} maxLength={200} error={state?.fieldErrors?.name} />
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText="Creating…">Create organization</SubmitButton>
      </div>
    </form>
  );
}
