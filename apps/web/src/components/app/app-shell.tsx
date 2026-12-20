"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { Icon, type IconName } from "@/components/site/icons";
import { activeHref, appBreadcrumbs, type NavLabel } from "@/lib/navigation";

/** One tab every WARM_STEP_MS (the free server is small), and again at most once a minute.
 *  A loaded tab stays usable for three minutes (readPrivate in lib/api.ts). */
const WARM_START_MS = 800;
const WARM_STEP_MS = 600;
const WARM_AGAIN_MS = 60_000;

/** When this browser tab last preloaded which company. Kept across page refreshes, so pressing refresh
 *  again and again cannot use up the person's requests per minute. */
const warmedKey = "c2c-preloaded";
function recentlyWarmed(org: string): boolean {
  try {
    const [last, at] = (sessionStorage.getItem(warmedKey) ?? "").split("|");
    return last === org && Date.now() - Number(at) < WARM_AGAIN_MS;
  } catch {
    return true; // storage blocked: only load tabs the pointer reaches
  }
}

const isCompanyTab = (href: string) => href.startsWith("/app/orgs/");

/** Loads the other tabs of the company being viewed ahead of the click, one by one once the page has
 *  settled. Returns a function that loads one tab at once, for when the pointer reaches it. */
function useTabPreload(current: string | undefined, groups: ShellNavGroup[]) {
  const pathname = usePathname();
  const router = useRouter();
  const org = /^\/app\/orgs\/[^/]+/.exec(pathname)?.[0] ?? "";
  // A string, so a re-render with the same menu does not restart the queue.
  const tabs = groups.flatMap((g) => g.items.map((i) => i.href)).filter((h) => org && h.startsWith(org)).join(" ");
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), [org]); // carries on while tabs change
  useEffect(() => {
    if (!tabs || recentlyWarmed(org)) return;
    sessionStorage.setItem(warmedKey, `${org}|${Date.now()}`);
    const queue = tabs.split(" ");
    const next = () => {
      const href = document.visibilityState === "visible" ? queue.shift() : undefined;
      if (href && href !== window.location.pathname) router.prefetch(href, { kind: "full" });
      if (queue.length) timer.current = window.setTimeout(next, WARM_STEP_MS);
    };
    timer.current = window.setTimeout(next, WARM_START_MS);
  }, [org, pathname, tabs, router]);
  return (href: string) => {
    // Staff pages are left out: opening a customer's data there is recorded, and a preload is no visit.
    if (isCompanyTab(href) && href !== current) router.prefetch(href, { kind: "full" });
  };
}

export type ShellNavGroup = { title: string; label: string; items: { href: string; icon: IconName; text: string }[] };

/**
 * Signed-in app frame: side menu (always shown from 1024 px; a slide-in panel with a menu button
 * below that), top bar and main area. The menu content comes from the server as `sidebar`.
 */
export function AppFrame({
  sidebar,
  topBar,
  breadcrumbs,
  children,
  labels,
}: {
  sidebar: ReactNode;
  topBar: ReactNode;
  breadcrumbs: ReactNode;
  children: ReactNode;
  labels: { openMenu: string; closeMenu: string };
}) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", onKey);
    document.documentElement.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.documentElement.style.overflow = "";
    };
  }, [open]);

  return (
    <div className="flex min-h-screen">
      {open ? (
        <button
          type="button"
          tabIndex={-1}
          aria-hidden="true"
          className="fixed inset-0 z-40 bg-black/40 lg:hidden"
          onClick={() => setOpen(false)}
        />
      ) : null}
      <aside
        id={panelId}
        // A tap on any link in the slide-in menu closes it (the page changes underneath).
        onClick={(e) => {
          if ((e.target as Element).closest("a")) setOpen(false);
        }}
        className={`fixed inset-y-0 start-0 z-50 flex w-72 flex-col gap-6 overflow-y-auto border-e border-border bg-surface p-4 transition-transform duration-200 lg:sticky lg:top-0 lg:h-screen lg:w-64 lg:shrink-0 lg:translate-x-0 ${
          open ? "translate-x-0" : "max-lg:invisible -translate-x-full"
        }`}
      >
        {sidebar}
      </aside>
      <div className="relative isolate flex min-w-0 flex-1 flex-col">
        <span aria-hidden className="app-backdrop pointer-events-none fixed inset-0 -z-10" />
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-border bg-glass px-4 py-2.5 backdrop-blur-xl sm:px-6">
          <button
            type="button"
            className="inline-grid size-10 place-items-center rounded-md text-text hover:bg-surface-muted lg:hidden"
            aria-expanded={open}
            aria-controls={panelId}
            aria-label={open ? labels.closeMenu : labels.openMenu}
            onClick={() => setOpen((o) => !o)}
          >
            <Icon name={open ? "close" : "menu"} />
          </button>
          {topBar}
        </header>
        <main id="main" className="flex-1 px-4 py-6 sm:px-6 sm:py-8 xl:px-10">
          <div className="mx-auto w-full max-w-[1440px]">
            {breadcrumbs}
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}

/** Menu groups with the current page highlighted. */
export function NavGroups({ groups }: { groups: ShellNavGroup[] }) {
  const pathname = usePathname();
  const current = activeHref(
    pathname,
    groups.flatMap((g) => g.items.map((i) => i.href)),
  );
  const preload = useTabPreload(current, groups);
  return (
    <>
      {groups.map((g) => (
        <nav key={g.title} aria-label={g.label}>
          <p className="mb-1 truncate px-2 text-xs font-semibold uppercase tracking-wide text-text-muted">{g.title}</p>
          <ul className="flex flex-col gap-0.5">
            {g.items.map((item) => {
              const active = item.href === current;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onPointerEnter={() => preload(item.href)}
                    onFocus={() => preload(item.href)}
                    aria-current={active ? "page" : undefined}
                    className={`flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm transition-colors ${
                      active ? "bg-accent-soft font-medium text-navy" : "text-text hover:bg-surface-muted"
                    }`}
                  >
                    <Icon name={item.icon} className={`size-4 ${active ? "text-accent" : "text-text-muted"}`} />
                    {item.text}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      ))}
    </>
  );
}

/** "Home › Company › Page" trail for the current address. */
export function AppBreadcrumbs({
  labels,
  orgNames,
  navLabel,
}: {
  labels: Record<NavLabel, string>;
  orgNames: Record<string, string>;
  navLabel: string;
}) {
  const pathname = usePathname();
  const crumbs = appBreadcrumbs(pathname, orgNames);
  if (crumbs.length < 2) return null;
  return (
    <nav aria-label={navLabel} className="mb-4">
      <ol className="flex flex-wrap items-center gap-1.5 text-sm text-text-muted">
        {crumbs.map((c, i) => {
          const text = "label" in c ? labels[c.label] : c.text;
          const last = i === crumbs.length - 1;
          return (
            <li key={`${i}-${text}`} className="flex min-w-0 items-center gap-1.5">
              {c.href ? (
                <Link href={c.href} className="truncate rounded-sm hover:text-text">
                  {text}
                </Link>
              ) : (
                <span aria-current={last ? "page" : undefined} className={`truncate ${last ? "font-medium text-text" : ""}`}>
                  {text}
                </span>
              )}
              {last ? null : <Icon name="chevronDown" className="size-3.5 -rotate-90 opacity-60" />}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
