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

export type ShellNavGroup = {
  title: string;
  label: string;
  /** Where "New AI task" goes for this company, when the person may ask the AI team. */
  newTask?: string;
  items: { href: string; icon: IconName; text: string; section?: string }[];
};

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
        // "dark" here gives everything in the menu the dark palette: it is deep navy in both modes.
        className={`dark fixed inset-y-0 start-0 z-50 flex w-72 flex-col gap-5 overflow-hidden bg-linear-to-b from-ink-raised to-ink p-3 pt-4 text-text shadow-lift ring-1 ring-on-ink/10 transition-transform duration-200 max-lg:rounded-e-3xl lg:sticky lg:top-3 lg:my-3 lg:ms-3 lg:h-[calc(100dvh-1.5rem)] lg:w-64 lg:shrink-0 lg:translate-x-0 lg:rounded-3xl ${
          open ? "translate-x-0" : "max-lg:invisible -translate-x-full"
        }`}
      >
        <span aria-hidden className="pointer-events-none absolute -top-24 -right-20 -z-10 size-64 rounded-full bg-coral/20 blur-3xl" />
        {sidebar}
      </aside>
      <div className="relative isolate flex min-w-0 flex-1 flex-col">
        <span aria-hidden className="app-backdrop pointer-events-none fixed inset-0 -z-10" />
        {/* From 1024 px the bar runs on behind the floating menu (its width plus its margin), so there is no seam. */}
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-border bg-glass px-4 py-2.5 backdrop-blur-xl sm:px-6 lg:-ms-67">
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

/** Menu groups with the current page highlighted. The group you are in is open and the others are
 *  folded; on pages outside every group (home, security) all are open. A click on a title overrides that. */
export function NavGroups({ groups, newTask }: { groups: ShellNavGroup[]; newTask: string }) {
  const pathname = usePathname();
  const id = useId();
  const [chosen, setChosen] = useState<Record<string, boolean>>({});
  const current = activeHref(
    pathname,
    groups.flatMap((g) => g.items.map((i) => i.href)),
  );
  const preload = useTabPreload(current, groups);
  const here = groups.find((g) => g.items.some((i) => i.href === current));
  // The company being viewed; elsewhere, the first one where the person may ask.
  const taskHref = here && isCompanyTab(current ?? "") ? here.newTask : groups.find((g) => g.newTask)?.newTask;

  return (
    <>
      {taskHref ? (
        <Link
          href={taskHref}
          onPointerEnter={() => preload(taskHref)}
          onFocus={() => preload(taskHref)}
          className="mt-1 flex shrink-0 items-center justify-center gap-2 rounded-full bg-navy px-4 py-2.5 text-sm font-medium text-bg transition-colors hover:bg-navy/90 active:scale-[0.98]"
        >
          <Icon name="plus" className="size-4" />
          {newTask}
        </Link>
      ) : null}
      {groups.map((g, n) => {
        const key = g.items[0]?.href ?? g.title; // two companies can share a name
        const open = chosen[key] ?? (!here || g === here);
        const listId = `${id}-${n}`;
        return (
          <nav key={key} aria-label={g.label}>
            <button
              type="button"
              aria-expanded={open}
              aria-controls={listId}
              onClick={() => setChosen((c) => ({ ...c, [key]: !open }))}
              className="flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-start text-sm font-medium text-navy transition-colors hover:bg-navy/10"
            >
              <span className="truncate" title={g.title}>
                {g.title}
              </span>
              <Icon
                name="chevronDown"
                className={`size-4 shrink-0 text-text-muted transition-transform duration-200 ${open ? "" : "-rotate-90"}`}
              />
            </button>
            <ul id={listId} hidden={!open} className="mt-1">
              {g.items.map((item, i) => {
                const active = item.href === current;
                return (
                  <li key={item.href} className="mt-0.5">
                    {item.section && item.section !== g.items[i - 1]?.section ? (
                      <p className="px-2 pt-3 pb-1 text-xs text-text-muted">{item.section}</p>
                    ) : null}
                    <Link
                      href={item.href}
                      onPointerEnter={() => preload(item.href)}
                      onFocus={() => preload(item.href)}
                      aria-current={active ? "page" : undefined}
                      className={`group flex items-center gap-2.5 rounded-xl px-1.5 py-1 text-sm transition-colors ${
                        active ? "bg-navy/12 font-medium text-navy" : "text-text hover:bg-navy/6 hover:text-navy"
                      }`}
                    >
                      <span
                        className={`inline-grid size-7 shrink-0 place-items-center rounded-lg transition-colors ${
                          active ? "bg-coral text-on-ink" : "text-text-muted group-hover:text-navy"
                        }`}
                      >
                        <Icon name={item.icon} className="size-4" />
                      </span>
                      <span className="truncate">{item.text}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        );
      })}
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
