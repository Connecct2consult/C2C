import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Icon } from "@/components/site/icons";
import { api } from "@/lib/api";
import { badge } from "@/lib/notifications";
import type { ApiSchemas } from "@/lib/types";

/** Search box in the top bar: a plain form, so it works before any script loads. */
export async function HeaderSearch() {
  const t = await getTranslations("app");
  return (
    <>
      <form action="/app/search" method="get" role="search" className="max-md:hidden">
        <label htmlFor="header-q" className="sr-only">
          {t("searchLabel")}
        </label>
        <div className="relative">
          <Icon name="search" className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-text-muted" />
          <input
            id="header-q"
            name="q"
            type="search"
            minLength={2}
            maxLength={100}
            placeholder={t("searchPlaceholder")}
            className="w-56 rounded-md border border-border bg-surface py-1.5 ps-8 pe-3 text-sm lg:w-72"
          />
        </div>
      </form>
      <Link
        href="/app/search"
        className="inline-flex size-9 items-center justify-center rounded-md border border-border hover:bg-surface-muted md:hidden"
      >
        <Icon name="search" className="size-4" label={t("navSearch")} />
      </Link>
    </>
  );
}

/** Bell with the number of unread notifications. */
export async function NotificationBell() {
  const t = await getTranslations("app");
  let unread = 0;
  try {
    unread = (await api<ApiSchemas["UnreadCount"]>("/v1/me/notifications/unread-count")).unread;
  } catch {
    unread = 0; // the bell must never break the page around it; the notifications page shows errors
  }
  return (
    <Link
      href="/app/notifications"
      aria-label={t("bell", { count: unread })}
      className="relative inline-flex size-9 items-center justify-center rounded-md border border-border hover:bg-surface-muted"
    >
      <Icon name="bell" className="size-4" />
      {unread > 0 ? (
        <span
          aria-hidden="true"
          className="absolute -end-1.5 -top-1.5 min-w-5 rounded-full bg-accent px-1 text-center text-[11px] leading-5 font-semibold text-bg tabular-nums"
        >
          {badge(unread)}
        </span>
      ) : null}
    </Link>
  );
}
