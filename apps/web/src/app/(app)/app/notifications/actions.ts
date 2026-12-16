"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { NOTIFICATION_KINDS, safeAppPath } from "@/lib/notifications";

/** Marks the notification read, then opens what it is about. */
export async function openNotification(id: string, href: string): Promise<void> {
  if (isUuid(id)) {
    try {
      await api(`/v1/me/notifications/${id}/read`, { method: "POST" });
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e;
    }
  }
  revalidatePath("/app", "layout"); // the bell count
  redirect(safeAppPath(href));
}

export async function markAllRead(): Promise<void> {
  await api("/v1/me/notifications/read-all", { method: "POST" });
  revalidatePath("/app", "layout");
}

/** Checkbox per kind: ticked = show it. Kinds not offered to this person are ignored by the API. */
export async function savePreferences(offered: string[], formData: FormData): Promise<void> {
  const kinds = NOTIFICATION_KINDS.filter((k) => offered.includes(k));
  await api("/v1/me/notification-preferences", {
    method: "PUT",
    body: JSON.stringify({ preferences: kinds.map((kind) => ({ kind, in_app: formData.get(kind) === "on" })) }),
  });
  revalidatePath("/app/notifications");
  redirect("/app/notifications?saved=1#prefs");
}
