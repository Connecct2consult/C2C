"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Icon, type IconName } from "./icons";

/* Interactive hero pieces for the inner pages. Every one says what it is (an example, or
   starting prices) and none of them sends anything anywhere. Text arrives as props. */

const CARD = "rounded-3xl border border-border bg-surface p-6 shadow-lift sm:p-7";

const MOTION_QUERY = "(prefers-reduced-motion: reduce)";
function useReducedMotion() {
  return useSyncExternalStore(
    (cb) => {
      const m = matchMedia(MOTION_QUERY);
      m.addEventListener("change", cb);
      return () => m.removeEventListener("change", cb);
    },
    () => matchMedia(MOTION_QUERY).matches,
    () => false,
  );
}

/** the current time, updated every 30 seconds; null until the page is running in the browser */
function useNow() {
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => {
    const first = window.setTimeout(() => setNow(new Date()), 0);
    const id = window.setInterval(() => setNow(new Date()), 30_000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(id);
    };
  }, []);
  return now;
}

function CardHead({ title, tag }: { title: string; tag?: string }) {
  return (
    <div className="mb-5 flex items-center justify-between gap-3">
      <h2 className="font-display text-xl text-navy">{title}</h2>
      {tag ? <span className="rounded-full bg-surface-muted px-2.5 py-1 text-xs text-text-muted">{tag}</span> : null}
    </div>
  );
}

const money = (n: number) => `$${Math.round(n).toLocaleString("en-US")}`;

/* ── AI: watch the team work ───────────────────────────────────── */

type AiStrings = {
  title: string; pick: string; planning: string; queued: string; working: string; done: string;
  review: string; waiting: string; approve: string; changes: string; approved: string; again: string; example: string;
};
type AiRequest = { label: string; tasks: { agent: string; task: string }[] };

export function AiTeamDemo({ t, requests }: { t: AiStrings; requests: AiRequest[] }) {
  const reduced = useReducedMotion();
  const [pick, setPick] = useState(0);
  const [run, setRun] = useState(0);
  const [step, setTick] = useState(0);
  const [approved, setApproved] = useState(false);
  const req = requests[pick];
  const n = req.tasks.length;
  const end = n + 4;

  useEffect(() => {
    if (reduced) return;
    const id = window.setInterval(() => setTick((k) => (k >= end ? k : k + 1)), 850);
    return () => window.clearInterval(id);
  }, [pick, run, reduced, end]);
  const restart = () => {
    setTick(0);
    setRun((x) => x + 1);
  };
  const tick = reduced ? end : step;

  const status = (i: number) => (tick < i + 1 ? "queued" : tick < i + 3 ? "working" : "done");

  return (
    <div className={CARD}>
      <CardHead title={t.title} tag={t.example} />
      <p className="mb-2 text-sm text-text-muted">{t.pick}</p>
      <div className="mb-5 flex flex-wrap gap-2" role="radiogroup" aria-label={t.pick}>
        {requests.map((r, i) => (
          <button
            key={r.label}
            type="button"
            role="radio"
            aria-checked={i === pick}
            onClick={() => {
              setPick(i);
              setApproved(false);
              restart();
            }}
            className={`rounded-full border px-3 py-1.5 text-left text-sm transition-colors duration-200 ${
              i === pick ? "border-navy bg-navy text-bg" : "border-border text-text hover:border-border-strong"
            }`}
          >
            {r.label}
          </button>
        ))}
      </div>

      <div aria-live="polite" className="flex flex-col gap-3">
        <p className="flex items-center gap-2 text-sm text-navy">
          <Icon name="compass" className="size-4 text-accent" />
          {t.planning}
        </p>
        <ol className="flex flex-col divide-y divide-border rounded-2xl border border-border">
          {req.tasks.map((task, i) => {
            const s = status(i);
            return (
              <li key={task.task} className="flex items-center justify-between gap-3 px-4 py-3">
                <div className="flex min-w-0 flex-col">
                  <span className={`text-sm ${s === "queued" ? "text-text-muted" : "text-navy"}`}>{task.task}</span>
                  <span className="text-xs text-text-muted">{task.agent}</span>
                </div>
                <span
                  className={`inline-flex shrink-0 items-center gap-1.5 text-xs ${
                    s === "done" ? "text-accent" : s === "working" ? "text-navy" : "text-text-muted"
                  }`}
                >
                  {s === "done" ? <Icon name="check" className="size-3.5" /> : null}
                  {t[s]}
                </span>
              </li>
            );
          })}
        </ol>
        <p className={`flex items-center gap-2 text-sm text-navy transition-opacity duration-300 ${tick >= n + 3 ? "opacity-100" : "opacity-0"}`}>
          <Icon name="shield" className="size-4 text-accent" />
          {t.review}
        </p>
        <div className={`transition-opacity duration-300 ${tick >= end ? "opacity-100" : "pointer-events-none opacity-0"}`}>
          {approved ? (
            <div className="flex flex-col items-start gap-3 rounded-2xl bg-surface-muted p-4">
              <p className="flex items-center gap-2 text-sm text-navy">
                <Icon name="check" className="size-4 text-accent" />
                {t.approved}
              </p>
              <button
                type="button"
                onClick={() => {
                  setApproved(false);
                  setPick((pick + 1) % requests.length);
                  restart();
                }}
                className="text-sm font-medium text-accent hover:underline"
              >
                {t.again}
              </button>
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-surface-muted p-4">
              <p className="text-sm font-medium text-navy">{t.waiting}</p>
              <div className="flex gap-2">
                <button type="button" onClick={() => setApproved(true)} className="rounded-full bg-navy px-4 py-1.5 text-sm text-bg transition-colors hover:bg-navy/90 active:scale-[0.98]">
                  {t.approve}
                </button>
                <button type="button" onClick={restart} className="rounded-full border border-border-strong px-4 py-1.5 text-sm text-navy transition-colors hover:bg-surface active:scale-[0.98]">
                  {t.changes}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/* ── Pricing: build your back office ───────────────────────────── */

export type BuilderItem = { id: string; area: string; name: string; price: string; amount: number };
type PricingStrings = { title: string; lead: string; total: string; none: string; selected: string; compare: string; note: string };

export function PricingBuilder({ t, items }: { t: PricingStrings; items: BuilderItem[] }) {
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(items.slice(0, 1).map((i) => i.id)));
  const total = useMemo(() => items.filter((i) => chosen.has(i.id)).reduce((s, i) => s + i.amount, 0), [items, chosen]);
  const toggle = (id: string) =>
    setChosen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <div className={CARD}>
      <CardHead title={t.title} />
      <p className="-mt-3 mb-4 text-sm text-text-muted">{t.lead}</p>
      <ul className="flex flex-col divide-y divide-border">
        {items.map((item) => {
          const on = chosen.has(item.id);
          return (
            <li key={item.id}>
              <label className="flex cursor-pointer items-center gap-3 py-2.5">
                <input type="checkbox" checked={on} onChange={() => toggle(item.id)} className="peer sr-only" />
                <span
                  aria-hidden
                  className={`inline-grid size-5 shrink-0 place-items-center rounded-md border transition-colors duration-150 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent ${
                    on ? "border-navy bg-navy text-bg" : "border-border-strong"
                  }`}
                >
                  {on ? <Icon name="check" className="size-3.5" /> : null}
                </span>
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="text-sm text-navy">{item.name}</span>
                  <span className="text-xs text-text-muted">{item.area}</span>
                </span>
                <span className="text-sm text-text-muted tabular-nums">{item.price}</span>
              </label>
            </li>
          );
        })}
      </ul>
      <div className="mt-4 flex flex-wrap items-end justify-between gap-3 border-t border-border pt-4" aria-live="polite">
        <div>
          <p className="font-display text-3xl text-navy tabular-nums">{total ? t.total.replace("{amount}", money(total)) : " "}</p>
          <p className="text-xs text-text-muted">{total ? `${chosen.size} ${t.selected}` : t.none}</p>
        </div>
        <a href="#flagship" className="text-sm font-medium text-accent underline-offset-4 hover:underline">
          {t.compare}
        </a>
      </div>
      <p className="mt-3 text-xs text-text-muted">{t.note}</p>
    </div>
  );
}

/* ── About: the time now where our clients are ─────────────────── */

type Place = { city: string; region: string; zone: string };

export function WorldClocks({ t, places }: { t: { title: string; day: string; night: string }; places: Place[] }) {
  const now = useNow();

  return (
    <div className={CARD}>
      <CardHead title={t.title} />
      <ul className="flex flex-col gap-4">
        {places.map((p) => {
          let time = "--:--";
          let hour = 12;
          let weekday = 1;
          if (now) {
            const parts = new Intl.DateTimeFormat("en-GB", { timeZone: p.zone, hour: "2-digit", minute: "2-digit", hourCycle: "h23", weekday: "short" }).formatToParts(now);
            const h = parts.find((x) => x.type === "hour")?.value ?? "12";
            const m = parts.find((x) => x.type === "minute")?.value ?? "00";
            const wd = parts.find((x) => x.type === "weekday")?.value ?? "Mon";
            time = `${h}:${m}`;
            hour = Number(h) + Number(m) / 60;
            weekday = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(wd);
          }
          const working = weekday > 0 && weekday < 6 && hour >= 9 && hour < 18;
          return (
            <li key={p.zone} className="flex flex-col gap-2">
              <div className="flex items-baseline justify-between gap-3">
                <span className="text-sm text-navy">
                  {p.city} <span className="text-text-muted">{p.region}</span>
                </span>
                <span className="flex items-baseline gap-3">
                  <span className={`text-xs ${working ? "text-accent" : "text-text-muted"}`}>{now ? (working ? t.day : t.night) : ""}</span>
                  <span className="font-display text-xl text-navy tabular-nums">{time}</span>
                </span>
              </div>
              {/* a 24-hour day: the working band, and where this city is now */}
              <div aria-hidden className="relative h-1.5 rounded-full bg-surface-muted">
                <span className="absolute inset-y-0 rounded-full bg-border-strong" style={{ left: `${(9 / 24) * 100}%`, width: `${(9 / 24) * 100}%` }} />
                {now ? <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-coral" style={{ left: `${(hour / 24) * 100}%` }} /> : null}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/* ── Advisory: try a cash forecast ─────────────────────────────── */

type ForecastStrings = { title: string; growth: string; costs: string; cash: string; runwayEnds: string; positive: string; flat: string; note: string; month: string; example: string };

export function ForecastPlayground({ t }: { t: ForecastStrings }) {
  const [growth, setGrowth] = useState(3);
  const [costGrowth, setCostGrowth] = useState(1);
  const points = useMemo(() => {
    let cash = 120_000;
    const out = [cash];
    for (let m = 1; m <= 12; m++) {
      cash += 40_000 * (1 + growth / 100) ** m - 45_000 * (1 + costGrowth / 100) ** m;
      out.push(cash);
    }
    return out;
  }, [growth, costGrowth]);

  const W = 320;
  const H = 150;
  const max = Math.max(160_000, ...points);
  const min = Math.min(-40_000, ...points);
  const x = (i: number) => (i / 12) * W;
  const y = (v: number) => H - ((v - min) / (max - min)) * H;
  const path = points.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const runsOut = points.findIndex((v) => v < 0);
  const verdict = runsOut > 0 ? t.runwayEnds.replace("{month}", String(runsOut)) : points[12] > points[0] ? t.positive : t.flat;
  const end = runsOut > 0 ? runsOut : 12;

  return (
    <div className={CARD}>
      <CardHead title={t.title} tag={t.example} />
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full overflow-visible" role="img" aria-label={`${t.cash}. ${verdict}`}>
        <line x1="0" x2={W} y1={y(0)} y2={y(0)} className="stroke-border-strong" strokeDasharray="3 4" />
        <path d={`${path} L${W},${H} L0,${H} Z`} className="fill-accent-soft" />
        <path d={path} fill="none" className="stroke-navy" strokeWidth="2" strokeLinejoin="round" />
        <circle cx={x(end)} cy={y(points[end])} r="4.5" className="fill-coral" />
      </svg>
      <div className="mt-1 flex justify-between text-xs text-text-muted">
        <span>{t.month} 1</span>
        <span>{t.month} 12</span>
      </div>
      <p className="mt-4 font-medium text-navy" aria-live="polite">{verdict}</p>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        {[
          { label: t.growth, value: growth, set: setGrowth },
          { label: t.costs, value: costGrowth, set: setCostGrowth },
        ].map((c) => (
          <label key={c.label} className="flex flex-col gap-2 text-sm text-text-muted">
            <span className="flex justify-between">
              {c.label}
              <span className="text-navy tabular-nums">{c.value}%</span>
            </span>
            <input type="range" min={-5} max={12} step={1} value={c.value} onChange={(e) => c.set(Number(e.target.value))} className="accent-[var(--c2c-coral)]" />
          </label>
        ))}
      </div>
      <p className="mt-4 text-xs text-text-muted">{t.note}</p>
    </div>
  );
}

/* ── Business solutions: your US launch, step by step ──────────── */

export function LaunchTracker({ t }: { t: { title: string; steps: string[]; note: string } }) {
  const reduced = useReducedMotion();
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const total = t.steps.length;
  useEffect(() => {
    if (reduced || paused) return;
    const id = window.setInterval(() => setActive((a) => (a + 1) % (total + 1)), 1500);
    return () => window.clearInterval(id);
  }, [reduced, paused, total]);
  const shown = reduced && !paused ? total : active;

  return (
    <div className={CARD} onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
      <CardHead title={t.title} />
      <div aria-hidden className="mb-5 h-1 overflow-hidden rounded-full bg-surface-muted">
        <span className="block h-full origin-left bg-coral transition-transform duration-500 ease-out" style={{ transform: `scaleX(${shown / total})` }} />
      </div>
      <ol className="flex flex-col">
        {t.steps.map((step, i) => {
          const done = i < shown;
          const current = i === shown;
          return (
            <li key={step}>
              <button
                type="button"
                onClick={() => {
                  setPaused(true);
                  setActive(i + 1);
                }}
                className="flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left transition-colors hover:bg-surface-muted"
              >
                <span
                  className={`inline-grid size-7 shrink-0 place-items-center rounded-full border text-xs tabular-nums transition-colors duration-300 ${
                    done ? "border-coral bg-coral text-white" : current ? "border-navy text-navy" : "border-border text-text-muted"
                  }`}
                >
                  {done ? <Icon name="check" className="size-3.5" /> : i + 1}
                </span>
                <span className={`text-sm transition-colors duration-300 ${done || current ? "text-navy" : "text-text-muted"}`}>{step}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <p className="mt-4 text-xs text-text-muted">{t.note}</p>
    </div>
  );
}

/* ── Tabs shared by the industry and topic pickers ─────────────── */

function useTabs(count: number) {
  const [i, setI] = useState(0);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const next = (i + (e.key === "ArrowRight" ? 1 : count - 1)) % count;
    setI(next);
    refs.current[next]?.focus();
  };
  return { i, setI, refs, onKey };
}

type Industry = { key: string; title: string; short: string; body: string; needs: string[]; icon: IconName };

export function IndustryPicker({ t, items }: { t: { title: string; needs: string; cta: string }; items: Industry[] }) {
  const { i, setI, refs, onKey } = useTabs(items.length);
  const item = items[i];
  return (
    <div className={CARD}>
      <CardHead title={t.title} />
      <div role="tablist" aria-label={t.title} className="mb-5 grid grid-cols-3 gap-2" onKeyDown={onKey}>
        {items.map((it, k) => (
          <button
            key={it.key}
            ref={(el) => {
              refs.current[k] = el;
            }}
            role="tab"
            type="button"
            id={`industry-tab-${it.key}`}
            aria-selected={k === i}
            aria-controls="industry-panel"
            tabIndex={k === i ? 0 : -1}
            onClick={() => setI(k)}
            className={`flex flex-col items-center gap-1.5 rounded-2xl border px-2 py-3 text-center text-xs transition-colors duration-200 ${
              k === i ? "border-navy bg-navy text-bg" : "border-border text-text-muted hover:border-border-strong hover:text-navy"
            }`}
          >
            <Icon name={it.icon} className="size-5" />
            <span className="leading-tight">{it.short}</span>
          </button>
        ))}
      </div>
      <div id="industry-panel" role="tabpanel" aria-labelledby={`industry-tab-${item.key}`} className="flex flex-col gap-3">
        <h3 className="font-display text-lg text-navy">{item.title}</h3>
        <p className="text-sm leading-relaxed text-text-muted">{item.body}</p>
        <p className="mt-1 text-xs text-text-muted">{t.needs}</p>
        <ul className="flex flex-col gap-2">
          {item.needs.map((need) => (
            <li key={need} className="flex items-center gap-2 text-sm text-navy">
              <Icon name="check" className="size-4 text-accent" />
              {need}
            </li>
          ))}
        </ul>
        <Link href="/book-consultation" className="mt-2 text-sm font-medium text-accent underline-offset-4 hover:underline">
          {t.cta}
        </Link>
      </div>
    </div>
  );
}

type Topic = { title: string; body: string };

export function TopicSwitcher({ t, topics }: { t: { title: string; soon: string; ask: string }; topics: Topic[] }) {
  const { i, setI, refs, onKey } = useTabs(topics.length);
  const topic = topics[i];
  return (
    <div className={CARD}>
      <CardHead title={t.title} />
      <div role="tablist" aria-label={t.title} className="mb-5 flex flex-wrap gap-2" onKeyDown={onKey}>
        {topics.map((tp, k) => (
          <button
            key={tp.title}
            ref={(el) => {
              refs.current[k] = el;
            }}
            role="tab"
            type="button"
            id={`topic-tab-${k}`}
            aria-selected={k === i}
            aria-controls="topic-panel"
            tabIndex={k === i ? 0 : -1}
            onClick={() => setI(k)}
            className={`rounded-full border px-3 py-1.5 text-sm transition-colors duration-200 ${
              k === i ? "border-navy bg-navy text-bg" : "border-border text-text-muted hover:border-border-strong hover:text-navy"
            }`}
          >
            {tp.title}
          </button>
        ))}
      </div>
      <div id="topic-panel" role="tabpanel" aria-labelledby={`topic-tab-${i}`} className="flex flex-col gap-3">
        <h3 className="font-display text-2xl text-navy">{topic.title}</h3>
        <p className="leading-relaxed text-text-muted">{topic.body}</p>
        <p className="flex items-center gap-2 text-sm text-text-muted">
          <Icon name="clock" className="size-4 text-accent" />
          {t.soon}
        </p>
        <Link href="/contact" className="text-sm font-medium text-accent underline-offset-4 hover:underline">
          {t.ask}
        </Link>
      </div>
    </div>
  );
}

/* ── Contact: when you will hear back ──────────────────────────── */

export function ReplyClock({ t }: { t: { title: string; yourTime: string; expect: string; tomorrow: string; note: string } }) {
  const now = useNow();

  let time = "--:--";
  let zone = "";
  let by = "";
  if (now) {
    time = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    zone = Intl.DateTimeFormat().resolvedOptions().timeZone.replace(/_/g, " ");
    const next = new Date(now);
    next.setDate(next.getDate() + 1);
    let days = 1;
    while (next.getDay() === 0 || next.getDay() === 6) {
      next.setDate(next.getDate() + 1);
      days += 1;
    }
    by = days === 1 ? t.tomorrow : next.toLocaleDateString([], { weekday: "long" });
  }

  return (
    <div className="rounded-2xl border border-border bg-surface p-5">
      <h2 className="mb-4 text-sm text-text-muted">{t.title}</h2>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <p className="text-xs text-text-muted">{t.yourTime}</p>
          <p className="font-display text-2xl text-navy tabular-nums">{time}</p>
          <p className="text-xs text-text-muted">{zone}</p>
        </div>
        <div>
          <p className="text-xs text-text-muted">{t.expect}</p>
          <p className="font-display text-2xl text-accent">{by}</p>
        </div>
      </div>
      <p className="mt-4 text-xs text-text-muted">{t.note}</p>
    </div>
  );
}

/* ── Home: hand off a task and see who takes it ────────────────── */

type HandoffStrings = {
  title: string; label: string; placeholder: string; send: string; try: string; suggestions: string[];
  plan: string; unsure: string; review: string; approve: string; again: string; note: string; example: string;
  tasks: Record<string, string>;
};
export type TeamMember = { key: string; name: string; icon: IconName };

/* plain keyword routing, enough to show the idea; the real product plans with Executive AI */
const ROUTES: [string, RegExp][] = [
  ["finance", /book|invoice|reconcil|payable|receivable|tax|payroll|expense|bank|statement|account|bill|paid|payment/i],
  ["fpa", /budget|forecast|cash|runway|variance|scenario|fundrais|model|pricing|quarter/i],
  ["analyst", /market|competit|research|data|kpi|metric|analy|report|insight/i],
  ["marketing", /campaign|marketing|content|seo|social|\bads?\b|brand|launch|post|newsletter|website/i],
  ["sales", /lead|sales|pipeline|proposal|prospect|deal|crm|quote/i],
  ["operations", /sop|process|procedure|project|workflow|hire|hiring|onboard|vendor|supplier|operation|schedul/i],
  ["communication", /email|meeting|follow|summar|minutes|reply|call|notes|message|letter/i],
];
const HANDOFF_EVENT = "c2c:handoff";

export function HandOff({ t, team }: { t: HandoffStrings; team: TeamMember[] }) {
  const reduced = useReducedMotion();
  const [text, setText] = useState("");
  const [req, setReq] = useState<string | null>(null);
  const [run, setRun] = useState(0);
  const [step, setStep] = useState(0);
  const [ph, setPh] = useState(t.placeholder);
  const picks = useMemo(() => (req ? ROUTES.filter(([, r]) => r.test(req)).map(([k]) => k).slice(0, 3) : []), [req]);
  const n = Math.max(picks.length, 1);
  const end = n + 3;

  useEffect(() => {
    window.dispatchEvent(new CustomEvent(HANDOFF_EVENT, { detail: req ? ["executive", ...picks] : [] }));
  }, [req, picks]);

  useEffect(() => {
    if (reduced || req === null) return;
    const id = window.setInterval(() => setStep((s) => (s >= end ? s : s + 1)), 650);
    return () => window.clearInterval(id);
  }, [run, reduced, req, end]);

  // the empty box types out example requests, so it is obvious what to do
  useEffect(() => {
    if (reduced || text) return;
    let i = 0;
    let c = 0;
    let dir = 1;
    const id = window.setInterval(() => {
      const s = t.suggestions[i];
      c += dir;
      if (c > s.length + 18) dir = -1;
      if (dir < 0 && c <= 0) {
        dir = 1;
        i = (i + 1) % t.suggestions.length;
      }
      setPh(s.slice(0, Math.max(0, Math.min(c, s.length))));
    }, 55);
    return () => window.clearInterval(id);
  }, [reduced, text, t.suggestions]);

  const shown = reduced ? end : step;
  const submit = (value: string) => {
    const v = value.trim();
    if (!v) return;
    setText(v);
    setReq(v);
    setStep(0);
    setRun((r) => r + 1);
  };
  const reset = () => {
    setReq(null);
    setText("");
  };

  const row = (on: boolean) =>
    `flex items-start gap-3 transition-[opacity,transform] duration-300 ease-out ${on ? "opacity-100" : "translate-y-1 opacity-0"}`;

  return (
    <div className={CARD}>
      <CardHead title={t.title} tag={t.example} />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(text);
        }}
        className="flex gap-2 rounded-2xl border border-border-strong bg-bg p-1.5 transition-colors focus-within:border-navy focus-within:ring-1 focus-within:ring-navy"
      >
        <label htmlFor="handoff-input" className="sr-only">
          {t.label}
        </label>
        <input
          id="handoff-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={ph || " "}
          maxLength={120}
          autoComplete="off"
          className="min-w-0 flex-1 bg-transparent px-3 text-sm text-navy placeholder:text-text-muted focus-visible:outline-none!"
        />
        <button
          type="submit"
          disabled={!text.trim()}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-navy px-4 py-2.5 text-sm text-bg transition-colors hover:bg-navy/90 active:scale-[0.98] disabled:opacity-40"
        >
          {t.send}
          <Icon name="arrowRight" className="size-4" />
        </button>
      </form>

      {req === null ? (
        <div className="mt-5 flex flex-col gap-2.5">
          <p className="text-xs text-text-muted">{t.try}</p>
          <div className="flex flex-wrap gap-2">
            {t.suggestions.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => submit(s)}
                className="rounded-full border border-border px-3 py-1.5 text-left text-sm text-text transition-colors hover:border-border-strong hover:text-navy"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="mt-5 flex flex-col gap-4">
          <ol aria-live="polite" className="flex flex-col gap-3.5">
            <li className={row(shown >= 1)}>
              <Icon name="compass" className="mt-0.5 size-4 shrink-0 text-accent" />
              <span className="text-sm text-navy">{t.plan}</span>
            </li>
            {picks.length ? (
              picks.map((k, i) => {
                const m = team.find((x) => x.key === k);
                return (
                  <li key={k} className={`${row(shown >= i + 2)} ml-7 rounded-xl border border-border px-3 py-2.5`}>
                    <Icon name={m?.icon ?? "spark"} className="mt-0.5 size-4 shrink-0 text-navy" />
                    <span className="flex flex-col">
                      <span className="text-sm font-medium text-navy">{m?.name ?? k}</span>
                      <span className="text-xs text-text-muted">{t.tasks[k]}</span>
                    </span>
                  </li>
                );
              })
            ) : (
              <li className={`${row(shown >= 2)} ml-7`}>
                <Icon name="message" className="mt-0.5 size-4 shrink-0 text-navy" />
                <span className="text-sm text-text-muted">{t.unsure}</span>
              </li>
            )}
            <li className={row(shown >= n + 2)}>
              <Icon name="shield" className="mt-0.5 size-4 shrink-0 text-accent" />
              <span className="text-sm text-navy">{t.review}</span>
            </li>
            <li className={row(shown >= n + 3)}>
              <Icon name="check" className="mt-0.5 size-4 shrink-0 text-accent" />
              <span className="text-sm font-medium text-navy">{t.approve}</span>
            </li>
          </ol>
          <button type="button" onClick={reset} className="self-start text-sm font-medium text-accent underline-offset-4 hover:underline">
            {t.again}
          </button>
        </div>
      )}
      <p className="mt-5 text-xs text-text-muted">{t.note}</p>
    </div>
  );
}

/** the AI team strip under the home hero; whoever takes the task above lights up */
export function TeamStrip({ team }: { team: TeamMember[] }) {
  const [active, setActive] = useState<string[]>([]);
  useEffect(() => {
    const on = (e: Event) => setActive((e as CustomEvent<string[]>).detail);
    window.addEventListener(HANDOFF_EVENT, on);
    return () => window.removeEventListener(HANDOFF_EVENT, on);
  }, []);
  return (
    <ul className="flex flex-wrap gap-x-6 gap-y-3 lg:justify-between">
      {team.map((e) => {
        const lit = active.includes(e.key);
        const dim = active.length > 0 && !lit;
        return (
          <li key={e.key} className={`flex items-center gap-2 text-sm transition-opacity duration-300 ${dim ? "text-text-muted opacity-60" : "text-navy"}`}>
            <span className={`inline-grid size-7 place-items-center rounded-lg transition-colors duration-300 ${lit ? "bg-navy text-bg" : "text-accent"}`}>
              <Icon name={e.icon} className="size-4" />
            </span>
            {e.name}
          </li>
        );
      })}
    </ul>
  );
}
