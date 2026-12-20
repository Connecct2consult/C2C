"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { ThemeIconButton } from "@/components/theme";
import { Wordmark } from "@/components/wordmark";
import { Icon, type IconName } from "./icons";
import { buttonClass } from "./ui";
import { isStaticSite } from "@/lib/site/static-site";

/** The app (sign-in) is not part of the GitHub Pages build, so its links are hidden there. */
const showLogIn = !isStaticSite();
/** Menu pages are the same for everyone, so load them whole ahead of the click. Not on GitHub Pages: the
 *  default already loads whole pages there, and forcing it left some menu clicks doing nothing. */
const WHOLE_PAGE = isStaticSite() ? undefined : true;

export type NavLabels = {
  label: string;
  services: string;
  servicesIntro: string;
  advisory: string;
  advisoryDesc: string;
  ai: string;
  aiDesc: string;
  solutions: string;
  solutionsDesc: string;
  industries: string;
  pricing: string;
  insights: string;
  about: string;
  contact: string;
  book: string;
  bookShort: string;
  logIn: string;
  openMenu: string;
  closeMenu: string;
  toggleTheme: string;
};

const isActive = (pathname: string, href: string) => pathname === href || pathname.startsWith(`${href}/`);

export function SiteNav({ l }: { l: NavLabels }) {
  const pathname = usePathname();
  const [scrolled, setScrolled] = useState(false);
  const [servicesOpen, setServicesOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  // The header blurs what is behind it, which makes it the frame for fixed children.
  // The menu panel therefore hangs below the header and is sized to the space left on screen.
  const headerRef = useRef<HTMLElement>(null);
  const [menuHeight, setMenuHeight] = useState<number>();
  const servicesRef = useRef<HTMLDivElement>(null);
  // A mouse that hovers opens the menu; the click that follows must not close it again.
  const hoverOpenedAt = useRef(0);
  const menuId = useId();
  const servicesId = useId();

  const services: { href: string; title: string; desc: string; icon: IconName }[] = [
    { href: "/advisory", title: l.advisory, desc: l.advisoryDesc, icon: "chart" },
    { href: "/ai", title: l.ai, desc: l.aiDesc, icon: "cpu" },
    { href: "/business-solutions", title: l.solutions, desc: l.solutionsDesc, icon: "globe" },
  ];
  const links = [
    { href: "/industries", title: l.industries },
    { href: "/pricing", title: l.pricing },
    { href: "/insights", title: l.insights },
    { href: "/about", title: l.about },
    { href: "/contact", title: l.contact },
  ];
  const servicesActive = services.some((s) => isActive(pathname, s.href));

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Close menus after navigation.
  const [lastPath, setLastPath] = useState(pathname);
  if (lastPath !== pathname) {
    setLastPath(pathname);
    setServicesOpen(false);
    setMobileOpen(false);
  }

  useEffect(() => {
    if (!servicesOpen && !mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setServicesOpen(false);
        setMobileOpen(false);
      }
    };
    const onClick = (e: MouseEvent) => {
      if (servicesRef.current && !servicesRef.current.contains(e.target as Node)) setServicesOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [servicesOpen, mobileOpen]);

  useEffect(() => {
    document.documentElement.style.overflow = mobileOpen ? "hidden" : "";
    return () => {
      document.documentElement.style.overflow = "";
    };
  }, [mobileOpen]);

  const linkClass = (active: boolean) =>
    `relative rounded-full px-3.5 py-2 text-sm transition-colors ${
      active ? "text-navy" : "text-text-muted hover:text-navy"
    }`;

  return (
    <header
      ref={headerRef}
      className={`sticky top-0 z-40 border-b backdrop-blur-xl backdrop-saturate-150 transition-[border-color,box-shadow] duration-300 ${

        scrolled || mobileOpen ? "border-border bg-[var(--c2c-glass)] shadow-soft" : "border-transparent bg-[var(--c2c-glass)]"
      }`}
    >
      <div className="mx-auto flex h-[4.25rem] w-full max-w-[1200px] items-center justify-between gap-6 px-5 sm:px-8">
        <Wordmark />

        <nav aria-label={l.label} className="hidden items-center lg:flex">
          <div
            ref={servicesRef}
            className="relative"
            onMouseEnter={() => {
              hoverOpenedAt.current = Date.now();
              setServicesOpen(true);
            }}
            onMouseLeave={() => setServicesOpen(false)}
          >
            <button
              type="button"
              aria-expanded={servicesOpen}
              aria-controls={servicesId}
              onClick={() => {
                if (Date.now() - hoverOpenedAt.current < 600) return;
                setServicesOpen((o) => !o);
              }}
              className={`${linkClass(servicesActive)} inline-flex items-center gap-1`}
            >
              {l.services}
              <Icon
                name="chevronDown"
                className={`size-3.5 transition-transform duration-200 ${servicesOpen ? "rotate-180" : ""}`}
              />
            </button>
            <div
              id={servicesId}
              className={`absolute top-full left-1/2 w-[26rem] -translate-x-1/2 pt-3 transition-[opacity,transform] duration-200 ease-out ${
                servicesOpen ? "visible translate-y-0 opacity-100" : "invisible -translate-y-1 opacity-0"
              }`}
            >
              <div className="overflow-hidden rounded-2xl border border-border bg-surface p-2 shadow-lift">
                <p className="px-3 pt-2 pb-1 text-xs text-text-muted">{l.servicesIntro}</p>
                <ul>
                  {services.map((s) => (
                    <li key={s.href}>
                      <Link
                        href={s.href}
                        prefetch={WHOLE_PAGE}
                        aria-current={isActive(pathname, s.href) ? "page" : undefined}
                        className="group flex items-start gap-3.5 rounded-xl p-3 transition-colors hover:bg-surface-muted"
                      >
                        <span className="mt-0.5 inline-grid size-9 shrink-0 place-items-center rounded-lg border border-border bg-bg text-accent transition-colors group-hover:border-accent/30">
                          <Icon name={s.icon} className="size-[1.1rem]" />
                        </span>
                        <span className="flex flex-col">
                          <span className="text-sm font-medium text-navy">{s.title}</span>
                          <span className="text-[0.8rem] leading-snug text-text-muted">{s.desc}</span>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              prefetch={WHOLE_PAGE}
              aria-current={isActive(pathname, link.href) ? "page" : undefined}
              className={linkClass(isActive(pathname, link.href))}
            >
              {link.title}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-1.5">
          <ThemeIconButton label={l.toggleTheme} />
          <div className="hidden items-center gap-1.5 sm:flex">
            {showLogIn ? (
              <span className="hidden xl:contents">
                <Link href="/login" className={buttonClass("ghost")}>
                  {l.logIn}
                </Link>
              </span>
            ) : null}
            <Link href="/book-consultation" prefetch={WHOLE_PAGE} className={buttonClass("primary")}>
              {l.bookShort}
            </Link>
          </div>
          <button
            type="button"
            className="inline-grid size-10 place-items-center rounded-full text-navy hover:bg-surface-muted lg:hidden"
            aria-expanded={mobileOpen}
            aria-controls={menuId}
            aria-label={mobileOpen ? l.closeMenu : l.openMenu}
            onClick={() => {
              const bottom = headerRef.current?.getBoundingClientRect().bottom ?? 0;
              setMenuHeight(Math.max(window.innerHeight - bottom, 0));
              setMobileOpen((o) => !o);
            }}
          >
            <Icon name={mobileOpen ? "close" : "menu"} className="size-5" />
          </button>
        </div>
      </div>

      {/* Mobile menu */}
      <div
        id={menuId}
        hidden={!mobileOpen}
        style={{ height: menuHeight }}
        className="absolute inset-x-0 top-full h-[calc(100dvh-4.25rem)] overflow-y-auto overscroll-contain border-t border-border bg-bg lg:hidden"
      >
        <nav aria-label={l.label} className="mx-auto flex max-w-[1200px] flex-col gap-8 px-5 py-8 sm:px-8">
          <div>
            <p className="eyebrow mb-3 text-text-muted">{l.services}</p>
            <ul className="grid gap-2">
              {services.map((s) => (
                <li key={s.href}>
                  <Link
                    href={s.href}
                    prefetch={WHOLE_PAGE}
                    aria-current={isActive(pathname, s.href) ? "page" : undefined}
                    className="flex items-center gap-4 rounded-2xl border border-border bg-surface p-4"
                  >
                    <span className="inline-grid size-10 place-items-center rounded-xl bg-accent-soft text-accent">
                      <Icon name={s.icon} />
                    </span>
                    <span className="flex flex-col">
                      <span className="font-medium text-navy">{s.title}</span>
                      <span className="text-sm text-text-muted">{s.desc}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
          <ul className="grid">
            {links.map((link) => (
              <li key={link.href} className="border-b border-border">
                <Link
                  href={link.href}
                  prefetch={WHOLE_PAGE}
                  aria-current={isActive(pathname, link.href) ? "page" : undefined}
                  className="flex items-center justify-between py-4 font-display text-2xl text-navy"
                >
                  {link.title}
                  <Icon name="arrowRight" className="size-5 text-text-muted" />
                </Link>
              </li>
            ))}
          </ul>
          <div className="grid gap-3 sm:grid-cols-2">
            <Link href="/book-consultation" prefetch={WHOLE_PAGE} className={buttonClass("primary", "lg")}>
              {l.book}
            </Link>
            {showLogIn ? (
              <Link href="/login" className={buttonClass("secondary", "lg")}>
                {l.logIn}
              </Link>
            ) : null}
          </div>
        </nav>
      </div>
    </header>
  );
}
