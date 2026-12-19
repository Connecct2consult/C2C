/**
 * Geometry for the dot sculpture on the home page (more scenes can be added here).
 * Every scene is a list of surface dots (with normals, for light and back-face culling)
 * and an optional set of moving "sparks" in the same space.
 * Layer = colour role: 0 muted, 1 coral, 2 navy. A dot with a zero normal is always drawn.
 */

export type Dot = { x: number; y: number; z: number; nx: number; ny: number; nz: number; layer: number };
export type Spark = { x: number; y: number; z: number; a: number };
export type Scene = {
  dots: Dot[];
  sparks?: (t: number) => Spark[];
  /** size multiplier */
  scale?: number;
  /** camera elevation in radians */
  elevation?: number;
  /** turning speed in radians per second */
  spin?: number;
};
export type SceneName = "stack";

const STEP = 0.07;

function span(h: number, step = STEP): number[] {
  const n = Math.max(1, Math.round((2 * h) / step));
  return Array.from({ length: n + 1 }, (_, i) => -h + (i * 2 * h) / n);
}

function box(out: Dot[], [cx, cy, cz]: number[], [hx, hy, hz]: number[], layer: number, step = STEP) {
  for (const u of span(hx, step)) for (const w of span(hz, step)) {
    out.push({ x: cx + u, y: cy + hy, z: cz + w, nx: 0, ny: 1, nz: 0, layer });
    out.push({ x: cx + u, y: cy - hy, z: cz + w, nx: 0, ny: -1, nz: 0, layer });
  }
  for (const v of span(hy, step)) {
    for (const w of span(hz, step)) {
      out.push({ x: cx + hx, y: cy + v, z: cz + w, nx: 1, ny: 0, nz: 0, layer });
      out.push({ x: cx - hx, y: cy + v, z: cz + w, nx: -1, ny: 0, nz: 0, layer });
    }
    for (const u of span(hx, step)) {
      out.push({ x: cx + u, y: cy + v, z: cz + hz, nx: 0, ny: 0, nz: 1, layer });
      out.push({ x: cx + u, y: cy + v, z: cz - hz, nx: 0, ny: 0, nz: -1, layer });
    }
  }
}

function fade(t: number) {
  return Math.sin(Math.PI * t);
}

/* ── scenes ─────────────────────────────────────────────────────── */

/** Home: your business, the AI team, advisor review; work rises through the stack. */
function stack(): Scene {
  const dots: Dot[] = [];
  [-1, 0, 1].forEach((y, i) => box(dots, [0, y, 0], [0.85, 0.1, 0.85], i));
  const packets = Array.from({ length: 9 }, (_, i) => ({ x: Math.sin(i * 2.1) * 0.6, z: Math.cos(i * 1.7) * 0.6, o: i / 9, v: 0.12 + (i % 3) * 0.035 }));
  return {
    dots,
    elevation: 0.5,
    scale: 0.8,
    sparks: (t) => packets.map((p) => {
      const k = (p.o + t * p.v) % 1;
      return { x: p.x, y: -1 + 2 * k, z: p.z, a: fade(k) };
    }),
  };
}

const BUILDERS: Record<SceneName, () => Scene> = { stack };

export function buildScene(name: SceneName): Scene {
  return BUILDERS[name]();
}
