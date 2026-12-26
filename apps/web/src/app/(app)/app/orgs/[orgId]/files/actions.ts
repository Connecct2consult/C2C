"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { MAX_FILE_BYTES, fileError, formatSize } from "@/lib/files";

async function message(e: unknown): Promise<string> {
  const t = await getTranslations("files");
  return t(`errors.${fileError(e instanceof ApiError ? e.code : undefined)}`, { max: formatSize(MAX_FILE_BYTES) });
}

/** After an upload (which goes through a route, not an action): show the new list. */
export async function refreshFiles(orgId: string): Promise<void> {
  if (isUuid(orgId)) revalidatePath(`/app/orgs/${orgId}/files`);
}

/** Moves a file to a folder and sets who may see it. */
export async function changeFile(orgId: string, fileId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(fileId)) return { error: (await getTranslations("common"))("invalidRequest") };
  try {
    await api(`/v1/orgs/${orgId}/files/${fileId}`, {
      method: "PATCH",
      body: JSON.stringify({ folder: String(formData.get("folder") ?? ""), restricted: formData.get("restricted") === "on" }),
    });
  } catch (e) {
    return { error: await message(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/files`, "layout");
  return { message: (await getTranslations("files"))("saved") };
}

export async function deleteFile(orgId: string, fileId: string): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(fileId)) return { error: (await getTranslations("common"))("invalidRequest") };
  try {
    await api(`/v1/orgs/${orgId}/files/${fileId}`, { method: "DELETE" });
  } catch (e) {
    // Already gone (404): the list shows the current state either way.
    if (!(e instanceof ApiError && e.status === 404)) return { error: await message(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/files`);
  redirect(`/app/orgs/${orgId}/files`);
}
