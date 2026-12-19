"use client";

import { useEffect, useRef } from "react";
import { buildScene, type SceneName } from "./dot-scenes";

/**
 * A slowly turning sculpture drawn as a field of dots, in the theme's colours
 * (muted, coral, navy), with small coral sparks that tell the page's story.
 * Canvas 2D only. Still under prefers-reduced-motion; re-reads colours when light/dark changes.
 */

function rgb(value: string): [number, number, number] {
  const v = value.trim();
  if (v.startsWith("#") && v.length === 7) {
    return [parseInt(v.slice(1, 3), 16), parseInt(v.slice(3, 5), 16), parseInt(v.slice(5, 7), 16)];
  }
  return [140, 150, 165];
}

export function DotSculpture({
  scene: sceneName,
  label,
  labels,
  compact = false,
  className = "",
}: {
  scene: SceneName;
  /** what the sculpture shows, for screen readers */
  label: string;
  /** optional side labels, bottom to top (used by the stack) */
  labels?: string[];
  compact?: boolean;
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const hostRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const host = hostRef.current;
    if (!canvas || !host) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const scene = buildScene(sceneName);
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const EL = scene.elevation ?? 0.5;
    const cosEl = Math.cos(EL);
    const sinEl = Math.sin(EL);
    const spin = scene.spin ?? 0.12;
    const lx = -0.45, ly = 0.75, lz = 0.48;

    let palette: [number, number, number][] = [];
    let spark: [number, number, number] = [0, 0, 0];
    let w = 0;
    let h = 0;
    let dpr = 1;
    let pointer = 0;
    let tilt = 0;
    let visible = true;
    let frame = 0;
    let last = 0;
    const start = performance.now();

    function draw(now: number) {
      if (!reduced) frame = requestAnimationFrame(draw);
      if (!visible || !ctx || (last && now - last < 30)) return;
      const dt = last ? Math.min(0.08, (now - last) / 1000) : 0;
      last = now;
      const time = reduced ? 0 : (now - start) / 1000;
      tilt += (pointer - tilt) * (1 - Math.exp(-3 * dt));
      const a = 0.62 + time * spin + tilt * 0.35;
      const ca = Math.cos(a);
      const sa = Math.sin(a);
      const S = (compact ? h * 0.42 : Math.min(w, h) * 0.34) * (scene.scale ?? 1);
      const cx = labels ? w * 0.44 : w / 2;
      const cy = h / 2;

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const out: { sx: number; sy: number; d: number; c: [number, number, number]; a: number; s: number }[] = [];
      for (const p of scene.dots) {
        const always = p.nx === 0 && p.ny === 0 && p.nz === 0;
        const nx1 = p.nx * ca - p.nz * sa;
        const nz1 = p.nx * sa + p.nz * ca;
        const nz2 = p.ny * sinEl + nz1 * cosEl;
        if (!always && nz2 < 0.02) continue;
        const ny2 = p.ny * cosEl - nz1 * sinEl;
        const x1 = p.x * ca - p.z * sa;
        const z1 = p.x * sa + p.z * ca;
        const y2 = p.y * cosEl - z1 * sinEl;
        const z2 = p.y * sinEl + z1 * cosEl;
        const lambert = always ? 0.7 : Math.max(0, nx1 * lx + ny2 * ly + nz2 * lz);
        out.push({ sx: cx + x1 * S, sy: cy - y2 * S, d: z2, c: palette[p.layer], a: Math.min(1, 0.28 + lambert * 0.8), s: 1.2 + lambert * 0.9 });
      }
      out.sort((m, n) => m.d - n.d);
      for (const q of out) {
        ctx.fillStyle = `rgba(${q.c[0]},${q.c[1]},${q.c[2]},${q.a})`;
        ctx.fillRect(q.sx - q.s / 2, q.sy - q.s / 2, q.s, q.s);
      }

      if (scene.sparks) {
        for (const k of scene.sparks(reduced ? 0.37 : time)) {
          const x1 = k.x * ca - k.z * sa;
          const z1 = k.x * sa + k.z * ca;
          const y2 = k.y * cosEl - z1 * sinEl;
          ctx.fillStyle = `rgba(${spark[0]},${spark[1]},${spark[2]},${0.9 * k.a})`;
          ctx.fillRect(cx + x1 * S - 1.5, cy - y2 * S - 1.5, 3, 3);
        }
      }
    }

    const redraw = () => {
      last = 0;
      if (reduced) frame = requestAnimationFrame(draw);
    };
    const readColours = () => {
      const css = getComputedStyle(host);
      palette = [
        rgb(css.getPropertyValue("--c2c-text-muted")),
        rgb(css.getPropertyValue("--c2c-coral")),
        rgb(css.getPropertyValue("--c2c-navy")),
      ];
      spark = rgb(css.getPropertyValue("--c2c-accent"));
      redraw();
    };
    const resize = () => {
      dpr = Math.min(2, window.devicePixelRatio || 1);
      w = host.clientWidth;
      h = host.clientHeight;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      redraw();
    };
    const onMove = (e: PointerEvent) => {
      const r = host.getBoundingClientRect();
      pointer = Math.max(-1, Math.min(1, ((e.clientX - r.left) / r.width - 0.5) * 2));
    };
    const onLeave = () => (pointer = 0);

    readColours();
    const themeWatch = new MutationObserver(readColours);
    themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-theme", "style"] });
    const ro = new ResizeObserver(resize);
    ro.observe(host);
    resize();
    const io = new IntersectionObserver(([entry]) => (visible = entry.isIntersecting));
    io.observe(host);
    host.addEventListener("pointermove", onMove);
    host.addEventListener("pointerleave", onLeave);
    if (!reduced) frame = requestAnimationFrame(draw);

    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
      io.disconnect();
      themeWatch.disconnect();
      host.removeEventListener("pointermove", onMove);
      host.removeEventListener("pointerleave", onLeave);
    };
  }, [sceneName, labels, compact]);

  return (
    <figure className={`relative mx-auto w-full ${compact ? "max-w-[420px]" : "max-w-[560px]"} ${className}`} aria-label={label}>
      <div ref={hostRef} className={`relative w-full ${compact ? "aspect-[16/10]" : "aspect-square"}`}>
        <canvas ref={canvasRef} aria-hidden className="absolute inset-0 block" />
      </div>
      {labels ? (
        // one label per slab; the stack turns around its vertical axis, so each slab keeps its height
        <ol aria-hidden className="pointer-events-none absolute inset-y-0 right-0 hidden flex-col-reverse justify-center gap-[22%] sm:flex">
          {labels.map((l) => (
            <li key={l} className="flex items-center gap-2 text-xs text-text-muted">
              <span className="h-px w-6 bg-border-strong" />
              {l}
            </li>
          ))}
        </ol>
      ) : null}
    </figure>
  );
}

/** Home hero: your business, the AI team, advisor review. */
export function LayerSculpture({ labels }: { labels: [string, string, string] }) {
  return <DotSculpture scene="stack" labels={labels} label={labels.slice().reverse().join(", ")} />;
}
