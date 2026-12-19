import { Icon, type IconName } from "@/components/site/icons";
import type { RosterState } from "@/lib/roster";

/** A small robot face for an AI employee. Its eyes show what it is doing; it only moves while it
 *  is working (see .bot-working in globals.css). Drawn in code with design tokens, no images. */

const AGENT_ICONS: [RegExp, IconName][] = [
  [/exec/, "compass"], [/fpa|plan/, "chart"], [/financ|account/, "calculator"], [/analy/, "search"],
  [/market/, "target"], [/sales/, "handshake"], [/oper/, "workflow"], [/comm|support/, "message"],
];
export const agentIcon = (key: string): IconName => AGENT_ICONS.find(([r]) => r.test(key))?.[1] ?? "spark";

function Eyes({ state }: { state: RosterState }) {
  switch (state) {
    case "working":
      return (
        <g className="fill-on-ink-accent">
          <rect className="bot-eye" x="16.5" y="19.5" width="4" height="6" rx="2" />
          <rect className="bot-eye" x="27.5" y="19.5" width="4" height="6" rx="2" />
        </g>
      );
    case "waiting":
      return (
        <g className="fill-on-ink-accent">
          <circle cx="18.5" cy="21" r="2.4" />
          <circle cx="29.5" cy="21" r="2.4" />
          <rect x="21.5" y="26.5" width="5" height="1.8" rx="0.9" />
        </g>
      );
    case "done":
      return (
        <g className="stroke-on-ink" fill="none" strokeWidth="1.8" strokeLinecap="round">
          <path d="M16 23.5c1.2-2 3.8-2 5 0M27 23.5c1.2-2 3.8-2 5 0" />
          <path d="M21 27c1.8 1.3 4.2 1.3 6 0" />
        </g>
      );
    case "next":
      return (
        <g className="fill-on-ink">
          <circle cx="18.5" cy="22.5" r="2" />
          <circle cx="29.5" cy="22.5" r="2" />
        </g>
      );
    default:
      return (
        <g className="fill-on-ink-muted">
          <rect x="16" y="22" width="5" height="2" rx="1" />
          <rect x="27" y="22" width="5" height="2" rx="1" />
        </g>
      );
  }
}

export function AgentBot({
  agentKey,
  state,
  lead = false,
  size = "md",
}: {
  agentKey: string;
  state: RosterState;
  lead?: boolean;
  size?: "sm" | "md";
}) {
  const live = state === "working" || state === "waiting";
  return (
    <span aria-hidden className={`relative inline-block shrink-0 ${size === "sm" ? "size-10" : "size-14"}`}>
      <svg viewBox="0 0 48 48" className={`size-full ${state === "working" ? "bot-working" : ""}`}>
        <line x1="24" y1="5.5" x2="24" y2="10.5" className="stroke-border-strong" strokeWidth="1.6" strokeLinecap="round" />
        <circle cx="24" cy="4.5" r="2.6" className={live ? "fill-coral" : "fill-silver"} />
        <rect x="3.5" y="19" width="3.5" height="9" rx="1.75" className="fill-border-strong" />
        <rect x="41" y="19" width="3.5" height="9" rx="1.75" className="fill-border-strong" />
        <rect
          x="7"
          y="10.5"
          width="34"
          height="27"
          rx="10"
          className={lead ? "fill-navy" : "fill-surface stroke-border-strong"}
          strokeWidth={lead ? 0 : 1.2}
        />
        <rect x="11.5" y="14.5" width="25" height="18" rx="6.5" className="fill-ink" />
        <Eyes state={state} />
      </svg>
      <span
        className={`absolute -right-1 -bottom-1 inline-grid size-6 place-items-center rounded-full border-2 border-surface ${lead ? "bg-coral text-on-ink" : "bg-surface-muted text-accent"}`}
      >
        <Icon name={agentIcon(agentKey)} className="size-3" />
      </span>
    </span>
  );
}
