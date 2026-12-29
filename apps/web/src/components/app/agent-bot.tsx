import { type Person, type Pose, faceLook, poseFor } from "@/lib/faces";
import type { RosterState } from "@/lib/roster";

/** The robot of an AI employee: a rounded head, a dark screen for a face, glowing eyes and a small
 *  antenna, with its own colour (.bot-* in globals.css) and one accessory. AgentBot is the face
 *  alone, for small places; AgentDesk sits at a desk and shows what the employee is doing. Drawn in
 *  code, so nothing is downloaded. Both are decoration: the name and status are always in words. */

const SHELL = "fill-(--bot)";
const DEEP = "fill-(--bot-deep)";
const LINE = "stroke-(--bot-line)";
const PAPER = "fill-white";

function Eyes({ pose }: { pose?: Pose }) {
  const glow = "fill-(--bot-glow)";
  const mouth = <path d="M28.5 36.6c2 1.6 5 1.6 7 0" fill="none" className="stroke-(--bot-glow)" strokeWidth="1.9" strokeLinecap="round" />;
  switch (pose) {
    case "resting":
      return (
        <g className={glow} opacity="0.7">
          <rect x="21" y="29.5" width="7.2" height="2.4" rx="1.2" />
          <rect x="35.8" y="29.5" width="7.2" height="2.4" rx="1.2" />
        </g>
      );
    case "happy":
      return (
        <g fill="none" className="stroke-(--bot-glow)" strokeWidth="2.6" strokeLinecap="round">
          <path d="M20.8 30.5c1.6-3.6 5.800-3.6 7.400 0M35.800 30.500c1.600-3.600 5.800-3.600 7.400 0" />
          <path d="M27.500 35.500c2.500 2.700 6.500 2.700 9 0" />
        </g>
      );
    case "asking":
      return (
        <g className={glow}>
          <circle cx="24.6" cy="28.5" r="3.6" />
          <circle cx="39.4" cy="28.5" r="3.6" />
          <ellipse cx="32" cy="37" rx="2.2" ry="1.8" />
        </g>
      );
    case "waiting":
      return (
        <>
          <g className={glow}>
            <rect x="24" y="25" width="5.2" height="7.600" rx="2.600" />
            <rect x="38.800" y="25" width="5.200" height="7.600" rx="2.600" />
          </g>
          <path d="M29.500 37h5" className="stroke-(--bot-glow)" strokeWidth="1.900" strokeLinecap="round" />
        </>
      );
    default:
      return (
        <>
          <g className={glow} opacity="0.25">
            <rect x="20" y="23" width="9.200" height="12" rx="4.600" />
            <rect x="34.800" y="23" width="9.200" height="12" rx="4.600" />
          </g>
          <g className={glow}>
            <rect className="bot-eye" x="21.800" y="24.800" width="5.600" height="8.400" rx="2.800" />
            <rect className="bot-eye" x="36.600" y="24.800" width="5.600" height="8.400" rx="2.800" />
          </g>
          {mouth}
        </>
      );
  }
}

/** One thing each of them wears or carries. `second`: the other look. */
function Accessory({ who, second }: { who: Person; second: boolean }) {
  switch (who) {
    case "adam":
      return (
        <g transform="translate(32 44) scale(1.3) translate(-32 -47.5)">
          {second ? (
            <>
              <path d="M28.600 47.500h6.800l-1.500 4 3 7.300L32 62.600l-4.900-3.800 3-7.300z" className={`${SHELL} stroke-surface`} strokeWidth="1.200" />
              <path d="M29 57.600l5.800-3.600" className="stroke-white" strokeWidth="1.800" />
            </>
          ) : (
            <>
              <path d="M22 47h20l-4.500 7L32 49.500 26.500 54z" className={`${PAPER} stroke-silver`} />
              <path d="M29 49h6l-1.300 3.600 2.400 6.400L32 62.400 27.900 59l2.400-6.400z" className="fill-coral" />
            </>
          )}
        </g>
      );
    case "maya":
      return second ? (
        <>
          <circle cx="39.4" cy="29" r="9.4" className="fill-(--bot-glow)/20 stroke-white" strokeWidth="5" />
          <circle cx="39.4" cy="29" r="9.4" fill="none" className="stroke-(--bot)" strokeWidth="3" />
          <path d="M46.400 36.400L56 47.500" className="stroke-surface" strokeWidth="7.600" strokeLinecap="round" />
          <path d="M46.400 36.200L56 47.500" className="stroke-(--bot)" strokeWidth="4.400" strokeLinecap="round" />
        </>
      ) : (
        <>
          <path d="M52.500 53.500l6 6.500" className="stroke-surface" strokeWidth="8" strokeLinecap="round" />
          <circle cx="47" cy="47" r="10.500" className="fill-surface" />
          <circle cx="47" cy="47" r="7.300" className={`${PAPER} stroke-(--bot-deep)`} strokeWidth="3" />
          <path d="M53 53l5.500 6" className="stroke-(--bot-deep)" strokeWidth="4.400" strokeLinecap="round" />
        </>
      );
    case "sarah":
      return (
        <>
          <path d="M8.500 30C8.500 4 55.500 4 55.500 30" fill="none" className={second ? "stroke-(--bot)" : LINE} strokeWidth="4.200" />
          <rect x="3" y="21.500" width="11" height="19" rx="5.500" className={second ? SHELL : "fill-(--bot-line)"} />
          <rect x="50" y="21.500" width="11" height="19" rx="5.500" className={second ? SHELL : "fill-(--bot-line)"} />
          <rect x="6" y="26" width="3" height="10" rx="1.500" className={second ? PAPER : SHELL} />
          <rect x="55" y="26" width="3" height="10" rx="1.500" className={second ? PAPER : SHELL} />
        </>
      );
    case "david":
      return (
        <g fill="none" className={second ? "stroke-(--bot)" : "stroke-white"} strokeWidth={second ? 3.2 : 2.7}>
          <circle cx="24.300" cy="29" r="7.500" />
          <circle cx="39.700" cy="29" r="7.500" />
          <path d="M31 28h2M17 28l-5-2M47 28l5-2" />
        </g>
      );
    case "omar":
      return second ? (
        <>
          <rect x="36.500" y="37.500" width="25" height="24" rx="8" className="fill-surface" />
          <rect x="38.500" y="39.500" width="21" height="20" rx="6" className={SHELL} />
          <path d="M42.500 54.500l4.400-5 3.600 3 5-7" fill="none" className="stroke-white" strokeWidth="2.800" strokeLinecap="round" strokeLinejoin="round" />
        </>
      ) : (
        <>
          <circle cx="49" cy="49" r="12.600" className="fill-surface" />
          <circle cx="49" cy="49" r="10.600" className={`${PAPER} stroke-(--bot-deep)`} strokeWidth="1.600" />
          <path d="M43 50h3.200v5H43zM47.400 46.500h3.200V55h-3.200zM51.800 43H55v12h-3.200z" className={DEEP} />
        </>
      );
    case "emma": {
      const line = second ? "stroke-(--bot)" : LINE;
      const fill = second ? SHELL : "fill-(--bot-line)";
      return (
        <>
          <path d="M9.500 28C9.500 6 54.500 6 54.500 28" fill="none" className={line} strokeWidth="3" />
          <rect x="50" y="23" width="9" height="14.500" rx="4.500" className={fill} />
          <path d="M55 37c0 12-6 15.500-15 15.500" fill="none" className={line} strokeWidth="2.800" />
          <rect x="31.500" y="49.200" width="10.500" height="6.600" rx="3.300" className={second ? DEEP : fill} />
        </>
      );
    }
  }
}

function Head({ face, pose }: { face: string; pose?: Pose }) {
  const { who, second } = faceLook(face);
  const square = who === "adam" || who === "omar";
  return (
    <>
      <path d="M32 7v7" className={second ? "stroke-(--bot)" : "stroke-(--bot-deep)"} strokeWidth="2.4" />
      <circle cx="32" cy="5.4" r="3.4" className={SHELL} />
      <rect x="6.2" y="25" width="5" height="11" rx="2.5" className={DEEP} />
      <rect x="52.8" y="25" width="5" height="11" rx="2.5" className={DEEP} />
      {second ? (
        <rect x="11.5" y="14" width="41" height="33" rx={square ? 9 : 15} className="fill-(--bot-shell) stroke-(--bot)" strokeWidth="2.6" />
      ) : (
        <>
          <rect x="10.5" y="13" width="43" height="35" rx="13" className={SHELL} />
          <path d="M16 21c2-4 5-5.500 9-5.500h9" className="stroke-white/35" strokeWidth="2" fill="none" strokeLinecap="round" />
        </>
      )}
      <rect x="16" y="18.5" width="32" height="23.5" rx={second && square ? 6 : 9} className="fill-(--bot-screen)" />
      <Eyes pose={pose} />
      <Accessory who={who} second={second} />
    </>
  );
}

/** The face alone, for small places (easy to tell apart at 32 pixels). */
export function AgentBot({ face, className = "size-10" }: { face: string; className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 64 64" className={`bot-${faceLook(face).who} shrink-0 ${className}`}>
      <Head face={face} />
    </svg>
  );
}

const HAND = "fill-(--bot) stroke-surface";

/** At the desk with a laptop: closed when resting, typing when working, arms up when done, one hand
 *  up when it asks something, hands folded while it waits for its turn. */
export function AgentDesk({ face, state, className = "w-24" }: { face: string; state: RosterState; className?: string }) {
  const pose = poseFor(state);
  const arm = { fill: "none", className: "stroke-(--bot-deep)", strokeWidth: 5.5, strokeLinecap: "round" } as const;
  return (
    <svg aria-hidden data-pose={pose} viewBox="0 0 100 92" className={`bot-${faceLook(face).who} shrink-0 ${className}`}>
      {pose === "happy" || pose === "asking" ? <path d="M66 68C78 66 86 58 87 46" {...arm} /> : null}
      {pose === "happy" ? <path d="M34 68C22 66 14 58 13 46" {...arm} /> : null}
      <g className={pose === "working" ? "bot-working" : ""}>
        <rect x="33" y="46" width="34" height="36" rx="10" className={DEEP} />
        <g transform="translate(18 0)">
          <Head face={face} pose={pose} />
        </g>
      </g>
      {pose === "happy" || pose === "asking" ? <circle cx="87" cy="43" r="5" className={HAND} strokeWidth="1.500" /> : null}
      {pose === "happy" ? <circle cx="13" cy="43" r="5" className={HAND} strokeWidth="1.500" /> : null}
      {pose === "resting" ? (
        <rect x="32" y="75" width="36" height="4.500" rx="2" className="fill-(--bot-laptop)" />
      ) : (
        <>
          <rect x="33" y="60" width="34" height="19.500" rx="3" className="fill-(--bot-laptop) stroke-surface" strokeWidth="1.500" />
          <circle cx="50" cy="69.500" r="2.400" className={SHELL} />
        </>
      )}
      {pose === "working" ? (
        <>
          <circle cx="29.500" cy="76" r="4.500" className={`bot-hand ${HAND}`} strokeWidth="1.500" />
          <circle cx="70.500" cy="76" r="4.500" className={`bot-hand ${HAND}`} strokeWidth="1.500" />
        </>
      ) : null}
      {pose === "waiting" ? (
        <>
          <path d="M80 70h7v9h-7zM87 72.500h2.500v4H87" className="fill-(--bot-shell) stroke-(--bot-laptop)" strokeWidth="1.600" strokeLinejoin="round" />
          <circle cx="25" cy="76.500" r="4.500" className={HAND} strokeWidth="1.500" />
        </>
      ) : null}
      <rect x="4" y="79.500" width="92" height="4.500" rx="2.250" className="fill-border-strong" />
      <path d="M14 84v7M86 84v7" className="stroke-border-strong" strokeWidth="3.500" strokeLinecap="round" />
    </svg>
  );
}
