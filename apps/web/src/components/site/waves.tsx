/** Flowing brand waves, as on the 2026 brochure cover: two broad, soft ribbons (navy and coral)
 *  crossing the section. Purely decorative. Colours come from --c2c-wave-* (light/dark aware);
 *  `tone="ink"` is for dark panels. Motion: a slow drift, switched off for reduced motion. */
export function Waves({ tone = "default", className = "" }: { tone?: "default" | "ink"; className?: string }) {
  const navy = tone === "ink" ? "rgb(169 179 195 / 0.08)" : "var(--c2c-wave-1)";
  const coral = tone === "ink" ? "rgb(210 96 97 / 0.22)" : "var(--c2c-wave-2)";
  return (
    <svg
      aria-hidden
      focusable="false"
      viewBox="0 0 1440 640"
      preserveAspectRatio="xMidYMid slice"
      className={`pointer-events-none absolute inset-0 h-full w-full ${className}`}
    >
      <g className="wave-drift" fill="none" strokeLinecap="round">
        <path
          d="M-80 150 C 160 40, 330 120, 520 260 S 900 430, 1120 330 S 1420 240, 1560 420"
          stroke={navy}
          strokeWidth="34"
        />
        <path
          d="M-80 470 C 140 380, 300 420, 470 520 S 820 640, 1040 560 S 1340 470, 1560 620"
          stroke={coral}
          strokeWidth="26"
        />
      </g>
    </svg>
  );
}
