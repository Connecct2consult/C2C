import { getTranslations } from "next-intl/server";
import { Icon } from "./icons";

/* Original illustrations drawn in code (no stock imagery, no licensing questions, crisp at any size,
   and they follow light/dark mode). They depict the product idea only: no real data or metrics. */

const AGENTS = [
  { code: "EX", busy: false },
  { code: "FI", busy: true },
  { code: "FP", busy: true },
  { code: "BA", busy: false },
  { code: "MK", busy: false },
];

export async function CommandCenterVisual() {
  const t = await getTranslations("site.visual");
  const steps = [
    { title: t("stepReconcile"), by: t("stepReconcileBy"), done: true },
    { title: t("stepVariance"), by: t("stepVarianceBy"), done: true },
    { title: t("stepReview"), by: t("stepReviewBy"), done: true },
    { title: t("stepApprove"), by: t("stepApproveBy"), done: false },
  ];
  return (
    <figure className="relative" aria-label={`${t("commandCenter")}. ${t("taskTitle")}.`}>
      <div aria-hidden className="pointer-events-none absolute -inset-8 rounded-[3rem] bg-gradient-to-br from-accent/10 via-transparent to-transparent blur-2xl" />
      <div aria-hidden className="relative overflow-hidden rounded-3xl border border-border bg-surface shadow-lift">
        {/* window bar */}
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <div className="flex items-center gap-3">
            <span className="flex gap-1.5">
              <span className="size-2.5 rounded-full bg-border-strong" />
              <span className="size-2.5 rounded-full bg-border-strong" />
              <span className="size-2.5 rounded-full bg-border-strong" />
            </span>
            <span className="text-[0.8rem] font-medium text-navy">{t("commandCenter")}</span>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-2.5 py-1 font-mono text-[0.65rem] tracking-wider text-accent uppercase">
            <span className="pulse-dot size-1.5 rounded-full bg-accent" />
            {t("live")}
          </span>
        </div>
        <div className="grid grid-cols-[3.75rem_1fr]">
          {/* agent rail */}
          <div className="flex flex-col items-center gap-3 border-e border-border bg-bg/60 py-5">
            {AGENTS.map((a) => (
              <span
                key={a.code}
                className={`relative inline-grid size-9 place-items-center rounded-xl border font-mono text-[0.65rem] tracking-wide ${
                  a.busy ? "border-accent/30 bg-accent-soft text-accent" : "border-border bg-surface text-text-muted"
                }`}
              >
                {a.code}
                {a.busy ? <span className="pulse-dot absolute -top-0.5 -right-0.5 size-2 rounded-full border-2 border-surface bg-accent" /> : null}
              </span>
            ))}
          </div>
          {/* task */}
          <div className="flex flex-col gap-5 p-5 sm:p-6">
            <div className="flex flex-col gap-1">
              <span className="font-mono text-[0.65rem] tracking-widest text-text-muted uppercase">{t("task")}</span>
              <span className="text-[1.05rem] font-medium text-navy">{t("taskTitle")}</span>
              <span className="text-xs text-text-muted">{t("assigned")}</span>
            </div>
            <ol className="flex flex-col">
              {steps.map((s, i) => (
                <li key={s.title} className="relative flex gap-3.5 pb-4 last:pb-0">
                  {i < steps.length - 1 ? (
                    <span className={`absolute top-6 bottom-0 left-[0.6875rem] w-px ${s.done ? "bg-accent/40" : "bg-border"}`} />
                  ) : null}
                  <span
                    className={`relative z-10 inline-grid size-[1.375rem] shrink-0 place-items-center rounded-full ${
                      s.done ? "bg-accent text-accent-contrast" : "border border-dashed border-accent/60 bg-surface text-accent"
                    }`}
                  >
                    {s.done ? <Icon name="check" className="size-3" strokeWidth={2.4} /> : <span className="pulse-dot size-1.5 rounded-full bg-accent" />}
                  </span>
                  <span className="flex min-w-0 flex-1 items-start justify-between gap-3">
                    <span className="flex flex-col">
                      <span className={`text-sm ${s.done ? "text-text" : "font-medium text-navy"}`}>{s.title}</span>
                      <span className="text-xs text-text-muted">{s.by}</span>
                    </span>
                    <span className="mt-0.5 font-mono text-[0.65rem] tracking-wider text-text-muted uppercase">
                      {s.done ? t("done") : t("pending")}
                    </span>
                  </span>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>

      {/* floating approval card */}
      <div aria-hidden className="float-slow absolute -bottom-10 -left-4 w-[17rem] rounded-2xl border border-border bg-surface/95 p-4 shadow-lift backdrop-blur sm:-left-10">
        <div className="flex items-center gap-2.5">
          <span className="inline-grid size-8 place-items-center rounded-lg bg-accent-soft text-accent">
            <Icon name="shield" className="size-4" />
          </span>
          <div className="flex flex-col">
            <span className="text-sm font-medium text-navy">{t("approvalTitle")}</span>
            <span className="text-xs text-text-muted">{t("approvalBody")}</span>
          </div>
        </div>
        <div className="mt-3.5 grid grid-cols-2 gap-2">
          <span className="rounded-full bg-navy py-1.5 text-center text-xs font-medium text-bg">{t("approve")}</span>
          <span className="rounded-full border border-border py-1.5 text-center text-xs text-text-muted">{t("changes")}</span>
        </div>
      </div>
      <figcaption className="mt-14 ps-[16rem] text-end font-mono text-[0.65rem] leading-relaxed tracking-wider text-text-muted uppercase sm:ps-[15rem]">
        {(await getTranslations("site.common"))("illustration")}
      </figcaption>
    </figure>
  );
}

export async function ForecastVisual() {
  const t = await getTranslations("site.visual");
  const months = ["J", "F", "M", "A", "M", "J", "J", "A", "S"];
  return (
    <figure className="relative" aria-label={t("chartTitle")}>
      <div aria-hidden className="overflow-hidden rounded-3xl border border-border bg-surface p-6 shadow-lift sm:p-7">
        <div className="mb-6 flex items-center justify-between">
          <div className="flex flex-col">
            <span className="text-sm font-medium text-navy">{t("chartTitle")}</span>
            <span className="text-xs text-text-muted">{t("chartCaption")}</span>
          </div>
          <span className="flex gap-1.5">
            {["bg-accent", "bg-accent/40", "bg-border-strong"].map((c) => (
              <span key={c} className={`h-1.5 w-5 rounded-full ${c}`} />
            ))}
          </span>
        </div>
        <svg viewBox="0 0 400 200" className="h-auto w-full overflow-visible">
          <defs>
            <linearGradient id="fc-area" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor="var(--c2c-accent)" stopOpacity="0.22" />
              <stop offset="1" stopColor="var(--c2c-accent)" stopOpacity="0" />
            </linearGradient>
          </defs>
          {[40, 80, 120, 160].map((y) => (
            <line key={y} x1="0" x2="400" y1={y} y2={y} stroke="var(--c2c-border)" strokeDasharray="3 5" />
          ))}
          <path d="M0 150 C 50 140, 80 120, 130 118 S 210 92, 260 80 S 350 40, 400 30 L400 200 L0 200 Z" fill="url(#fc-area)" />
          <path className="draw" style={{ "--len": 520 } as React.CSSProperties} d="M0 150 C 50 140, 80 120, 130 118 S 210 92, 260 80 S 350 40, 400 30" fill="none" stroke="var(--c2c-accent)" strokeWidth="2.5" strokeLinecap="round" />
          <path d="M0 150 C 60 146, 100 135, 150 132 S 240 118, 300 110 S 370 96, 400 92" fill="none" stroke="var(--c2c-accent)" strokeOpacity="0.4" strokeWidth="2" strokeDasharray="5 6" />
          <path d="M0 150 C 60 152, 110 150, 160 152 S 260 150, 310 156 S 370 160, 400 162" fill="none" stroke="var(--c2c-border-strong)" strokeWidth="2" strokeDasharray="2 6" strokeLinecap="round" />
          <circle cx="260" cy="80" r="5" fill="var(--c2c-surface)" stroke="var(--c2c-accent)" strokeWidth="2.5" />
        </svg>
        <div className="mt-3 flex justify-between font-mono text-[0.65rem] text-text-muted">
          {months.map((m, i) => (
            <span key={i}>{m}</span>
          ))}
        </div>
      </div>
      <figcaption className="mt-3 text-end font-mono text-[0.65rem] tracking-wider text-text-muted uppercase">
        {(await getTranslations("site.common"))("illustration")}
      </figcaption>
    </figure>
  );
}

export async function RouteVisual() {
  const t = await getTranslations("site.visual");
  const steps = [
    { label: t("routeStepEntity"), icon: "building" as const },
    { label: t("routeStepBank"), icon: "landmark" as const },
    { label: t("routeStepPay"), icon: "card" as const },
  ];
  return (
    <figure aria-label={`${t("routeFrom")} — ${t("routeTo")}`}>
      <div aria-hidden className="relative overflow-hidden rounded-3xl border border-border bg-surface p-7 shadow-lift">
        <div className="bg-grid pointer-events-none absolute inset-0 opacity-50 [mask-image:radial-gradient(ellipse_at_center,black_20%,transparent_75%)]" />
        <svg viewBox="0 0 400 170" className="relative h-auto w-full overflow-visible">
          <path className="draw" style={{ "--len": 420 } as React.CSSProperties} d="M50 120 C 120 10, 280 10, 350 120" fill="none" stroke="var(--c2c-accent)" strokeWidth="2" strokeDasharray="0" />
          <path d="M50 120 C 120 10, 280 10, 350 120" fill="none" stroke="var(--c2c-accent)" strokeOpacity="0.2" strokeWidth="8" strokeLinecap="round" />
          {[50, 350].map((x) => (
            <g key={x}>
              <circle cx={x} cy="120" r="14" fill="var(--c2c-accent-soft)" />
              <circle cx={x} cy="120" r="6" fill="var(--c2c-accent)" />
            </g>
          ))}
        </svg>
        <div className="relative -mt-4 flex justify-between text-sm font-medium text-navy">
          <span>{t("routeFrom")}</span>
          <span className="text-end">{t("routeTo")}</span>
        </div>
        <div className="relative mt-7 grid grid-cols-3 gap-2.5">
          {steps.map((s, i) => (
            <div key={s.label} className="flex flex-col items-center gap-2 rounded-2xl border border-border bg-bg/70 px-2 py-4 text-center">
              <Icon name={s.icon} className="size-5 text-accent" />
              <span className="text-xs font-medium text-navy">{s.label}</span>
              <span className="font-mono text-[0.6rem] text-text-muted">0{i + 1}</span>
            </div>
          ))}
        </div>
      </div>
    </figure>
  );
}
