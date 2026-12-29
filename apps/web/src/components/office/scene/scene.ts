import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import type { Person } from "@/lib/faces";
import type { OfficeState, OfficeStatus, Worker } from "@/lib/office/types";
import { type Look, V, ball, box, canvasTexture, disposeAll, flat, gloss, limb, put, std, tube } from "./kit";
import { type Robot, buildRobot, expressionFor } from "./robot";
import { type ScreenWords, type Tones, buildScreen } from "./screens";

/** The 3D office: Adam in the middle, five desks around him, cables between them. It only draws what
 *  `state()` says; clicks and hovers go back through `onPick` and `onHover`. Loaded after the page
 *  (live-office.tsx), because three.js is large. */

export type SceneOptions = {
  box: HTMLElement;
  /** Phone layout: the desks stand closer together and further back. */
  narrow: boolean;
  /** Reduced motion: draw a still picture, again only when something changes. */
  still: boolean;
  state: () => OfficeState;
  look: (id: Person) => Look;
  dark: () => boolean;
  font: string;
  words: ScreenWords;
  tag: (id: Person) => HTMLElement | null;
  bubble: () => HTMLElement | null;
  onHover: (id: Person | null) => void;
  onPick: (id: Person | null) => void;
  /** The device took the 3D drawing away: show the simple list. */
  onLost: () => void;
};
export type OfficeScene = {
  hover(id: Person | null): void;
  focus(id: Person | null): void;
  zoom(factor: number): void;
  home(): void;
  handOver(from: Person, to: Person): void;
  celebrate(id: Person): void;
  /** The state, theme or size changed. */
  refresh(): void;
  repaint(): void;
  dispose(): void;
};

const PLACES: Record<Person, [number, number]> = {
  adam: [0, 0], maya: [0, -6.5], omar: [6.5, -1.9], sarah: [-4.5, 3.9], david: [4.5, 3.9], emma: [-6.5, -1.9],
};
const BOSS_SCALE = 1.22;
const ISLAND = 1.95;
/** Slower than this (seconds a picture) for a while and the detail goes down a step. */
const SLOW_FRAME = 1 / 42;
const SAMPLE = 50;

type Desk = {
  id: Person;
  at: [number, number];
  group: THREE.Group;
  inner: THREE.Group;
  robot: Robot;
  screen: ReturnType<typeof buildScreen>;
  ring: THREE.Mesh<THREE.TubeGeometry, THREE.MeshBasicMaterial>;
  ringMax: number;
  rug: THREE.MeshStandardMaterial;
  logo: THREE.MeshStandardMaterial;
  halo: THREE.Sprite;
  lid: THREE.Group;
  lamp: THREE.PointLight;
  pop: number;
  shown: number;
  jump: number;
};
type Cable = { from: Desk; to: Desk; curve: THREE.QuadraticBezierCurve3; mat: THREE.MeshBasicMaterial; texture: THREE.Texture; meshes: THREE.Mesh[] };
type Flyer = { group: THREE.Group; curve: THREE.QuadraticBezierCurve3; t: number; back?: boolean; low?: boolean };
type Bit = { mesh: THREE.Mesh; v: THREE.Vector3; life: number };

export function createOffice(o: SceneOptions): OfficeScene {
  const canvas = document.createElement("canvas");
  canvas.setAttribute("aria-hidden", "true");
  canvas.className = "absolute inset-0 block size-full cursor-grab touch-pan-y";
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  o.box.append(canvas);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.NeutralToneMapping;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(26, 1, 0.1, 200);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const surroundings = pmrem.fromScene(new RoomEnvironment(), 0.04);
  scene.environment = surroundings.texture;
  const sun = new THREE.DirectionalLight("#fff3e2", 2.6);
  sun.position.set(-7, 14, 9);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.radius = 6;
  sun.shadow.bias = -0.0006;
  sun.shadow.normalBias = 0.03;
  Object.assign(sun.shadow.camera, { left: -12, right: 12, top: 12, bottom: -12, far: 40 });
  const sky = new THREE.HemisphereLight("#dfe9ff", "#e9d9d0", 0.6);
  scene.add(sun, sky);

  const mats = {
    floor: std("#cfd9ea", { roughness: 0.95 }),
    slab: std("#f4f7fc", { roughness: 0.7 }),
    wood: std("#e2b98c", { roughness: 0.5 }),
    leg: std("#ffffff"),
    metal: std("#c9d0db", { metalness: 0.75, roughness: 0.3 }),
    chair: std("#33476b", { roughness: 0.8 }),
    leaf: std("#4f9d69", { roughness: 0.8 }),
    pot: std("#d9826b", { roughness: 0.8 }),
    cup: std("#ffffff"),
    paper: gloss("#ffffff"),
    line: std("#c3ccda"),
    casing: std("#ffffff", { roughness: 0.6 }),
  };
  const floor = put(tube(10.6, 10.9, 0.35, 96), mats.floor, scene, 0, -0.2, 0.6);
  floor.scale.set(o.narrow ? 0.72 : 0.95, 1, o.narrow ? 1.12 : 0.9);

  const glowMap = canvasTexture(64, 64, (g) => {
    const r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    r.addColorStop(0, "#fff");
    r.addColorStop(0.25, "#ffffffaa");
    r.addColorStop(1, "#fff0");
    g.fillStyle = r;
    g.fillRect(0, 0, 64, 64);
  });
  const glow = (colour: string, size: number, parent: THREE.Object3D) => {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowMap, color: colour, transparent: true, depthWrite: false, toneMapped: false }));
    s.scale.setScalar(size);
    parent.add(s);
    return s;
  };

  /* ── Desks ── */
  const targets: THREE.Mesh[] = [];
  const unseen = new THREE.MeshBasicMaterial({ visible: false });
  // The published types mark this constructor as protected; three.js itself documents extending it.
  const Curve3 = THREE.Curve as unknown as new () => THREE.Curve<THREE.Vector3>;
  class RingPath extends Curve3 {
    getPoint(t: number, out = V()) {
      const a = Math.PI * (2.5 - 2 * t);
      return out.set(Math.cos(a) * (ISLAND + 0.02), 0, Math.sin(a) * (ISLAND + 0.02));
    }
  }

  function buildDesk({ id, face }: Worker): Desk {
    const boss = id === "adam";
    const [px, pz] = PLACES[id];
    const at: [number, number] = o.narrow ? [px * 0.72, pz * 1.22] : [px, pz];
    const look = o.look(id);
    const group = new THREE.Group();
    group.position.set(at[0], 0, at[1]);
    group.rotation.y = -at[0] * 0.045;
    scene.add(group);
    const inner = new THREE.Group();
    inner.scale.setScalar(boss ? BOSS_SCALE : 1);
    group.add(inner);

    put(tube(ISLAND, ISLAND + 0.06, 0.16, 72), mats.slab, inner, 0, 0.05, 0.2);
    const rug = std(look.main, { roughness: 1 });
    put(tube(ISLAND - 0.3, ISLAND - 0.3, 0.03, 72), rug, inner, 0, 0.145, 0.2);
    const ring = put(new THREE.TubeGeometry(new RingPath(), 160, 0.055, 8), flat(look.main), inner, 0, 0.15, 0.2, false) as Desk["ring"];

    put(box(1, 1, 0.16, 0.08), mats.chair, inner, 0, 1.05, -0.56);
    put(tube(0.08, 0.08, 0.5), mats.metal, inner, 0, 0.4, -0.15);
    put(tube(0.42, 0.46, 0.07), mats.chair, inner, 0, 0.2, -0.15);
    put(box(1, 0.16, 0.9, 0.07), mats.chair, inner, 0, 0.66, -0.15);

    const robot = buildRobot(face, look);
    inner.add(robot.group);

    put(box(2.5, 0.1, 1.05, 0.05), mats.wood, inner, 0, 0.88, 0.92);
    for (const s of [-1, 1]) put(box(0.09, 0.72, 0.85, 0.03), mats.leg, inner, s * 1.12, 0.5, 0.92);

    // Laptop: the hinge is on the far side, so we see the glowing lid.
    const laptop = new THREE.Group();
    laptop.position.set(0, 0.94, 0.98);
    inner.add(laptop);
    put(box(0.88, 0.035, 0.56, 0.015), mats.metal, laptop, 0, 0.015, -0.12);
    const lid = new THREE.Group();
    lid.position.set(0, 0.03, 0.17);
    laptop.add(lid);
    put(box(0.88, 0.58, 0.035, 0.015), mats.metal, lid, 0, 0.29, 0);
    const logo = std(look.main, { emissive: look.main });
    put(tube(0.075, 0.075, 0.012, 32), logo, lid, 0, 0.3, 0.02, false).rotation.x = Math.PI / 2;
    const lamp = new THREE.PointLight("#a8e4ff", 0, 2.6, 1.6);
    lamp.position.set(0, 1.45, 0.95);
    inner.add(lamp);

    const side = at[0] > 0 ? -1 : 1;
    put(tube(0.09, 0.075, 0.18), mats.cup, inner, side * 0.78, 1.02, 0.75);
    put(tube(0.13, 0.1, 0.2), mats.pot, inner, -side * 0.95, 1.03, 0.68);
    for (let i = 0; i < 7; i++) {
      const leaf = put(ball(0.09), mats.leaf, inner, -side * 0.95 + Math.cos(i * 2.4) * 0.09, 1.2 + (i % 3) * 0.08, 0.68 + Math.sin(i * 2.4) * 0.09);
      leaf.scale.set(0.7, 1.5, 0.7);
      leaf.rotation.z = Math.cos(i * 2.4) * 0.6;
    }
    if (boss) {
      (["sarah", "emma", "omar"] as const).forEach((k, i) =>
        put(box(0.42 - i * 0.04, 0.06, 0.28, 0.015), std(o.look(k).main), inner, 0.8, 0.96 + i * 0.062, 1.12),
      );
    }

    const screen = buildScreen();
    screen.mesh.position.set((at[0] < 0 ? -1 : 1) * (boss ? 1.95 : id === "maya" ? 1.5 : 1.35), boss ? 2.45 : 2.75, -0.35);
    inner.add(screen.mesh);

    const target = put(tube(1.5, 1.7, 3.1, 16), unseen, inner, 0, 1.5, 0.3, false);
    target.userData.id = id;
    targets.push(target);
    const halo = glow(look.main, 0.7, robot.head);
    halo.position.y = 0.69;
    return { id, at, group, inner, robot, screen, ring, ringMax: ring.geometry.index!.count, rug, logo, halo, lid, lamp, pop: 0, shown: 0, jump: 0 };
  }
  const desks = new Map(o.state().workers.map((w) => [w.id, buildDesk(w)]));
  const desk = (id: Person) => desks.get(id)!;

  /* ── Cables from Adam to everyone, and between two who need each other ── */
  const dashes = canvasTexture(64, 4, (g) => {
    g.fillStyle = "#ffffff50";
    g.fillRect(0, 0, 64, 4);
    g.fillStyle = "#fff";
    g.fillRect(0, 0, 26, 4);
  });
  dashes.wrapS = THREE.RepeatWrapping;
  function buildCable(from: Desk, to: Desk, bend: number): Cable {
    const p = V(from.at[0], 0.07, from.at[1] + 0.2);
    const q = V(to.at[0], 0.07, to.at[1] + 0.2);
    const way = q.clone().sub(p);
    const aside = V(-way.z, 0, way.x).normalize().multiplyScalar(bend);
    way.normalize();
    p.addScaledVector(way, ISLAND * (from.id === "adam" ? BOSS_SCALE + 0.02 : 1));
    q.addScaledVector(way, -ISLAND);
    const curve = new THREE.QuadraticBezierCurve3(p, p.clone().lerp(q, 0.5).add(aside), q);
    const texture = dashes.clone();
    texture.repeat.set(curve.getLength() * 1.5, 1);
    texture.needsUpdate = true;
    const casing = put(new THREE.TubeGeometry(curve, 50, 0.085, 10), mats.casing, scene, 0, -0.035, 0);
    const mat = flat(o.look(to.id).main, { map: texture, transparent: true });
    const core = put(new THREE.TubeGeometry(curve, 50, 0.05, 8), mat, scene, 0, 0.03, 0, false);
    return { from, to, curve, mat, texture, meshes: [casing, core] };
  }
  const cables = [...desks.values()]
    .filter((d) => d.id !== "adam")
    .map((d) => buildCable(desk("adam"), d, d.id === "maya" ? 0 : d.at[1] > 0 === d.at[0] > 0 ? -0.5 : 0.5));
  /** The cable between two employees who need each other's work, made the first time they do. It
   *  bends outwards, around Adam. */
  function between(first: Person, then: Person): Cable {
    const from = desk(first);
    const to = desk(then);
    let cable = cables.find((c) => c.from === from && c.to === to);
    if (!cable) {
      const x = (from.at[0] + to.at[0]) / 2;
      const z = (from.at[1] + to.at[1]) / 2;
      const outwards = x * -(to.at[1] - from.at[1]) + z * (to.at[0] - from.at[0]) >= 0 ? 1 : -1;
      cable = buildCable(from, to, outwards * Math.max(0.5, 2 * (3.5 - Math.hypot(x, z))));
      cable.mat.opacity = 0;
      cables.push(cable);
    }
    return cable;
  }

  /* ── Papers and lights that travel when work is handed over, and a little confetti ── */
  const flyers: Flyer[] = [];
  const bits: Bit[] = [];
  const sheet = box(0.5, 0.64, 0.05, 0.02);
  const drop = (g: THREE.Object3D) => {
    scene.remove(g);
    g.traverse((c) => {
      if (c instanceof THREE.Mesh && c.geometry !== sheet) c.geometry.dispose();
      if ((c instanceof THREE.Mesh || c instanceof THREE.Sprite) && !Object.values(mats).includes(c.material)) c.material.dispose();
    });
  };
  function handOver(fromId: Person, toId: Person) {
    if (o.still) return;
    const from = desk(fromId);
    const to = desk(toId);
    if (fromId !== "adam" && toId !== "adam") between(fromId, toId);
    const colour = o.look(toId === "adam" ? fromId : toId).main;
    const group = new THREE.Group();
    put(sheet, mats.paper, group);
    [0.18, 0.08, -0.02].forEach((y, i) => put(box(0.32 - i * 0.05, 0.045, 0.02, 0.008), i ? mats.line : std(colour), group, -0.01, y, 0.03));
    glow(colour, 1.7, group).position.z = -0.1;
    scene.add(group);
    const p = from.group.position.clone().setY(2.6);
    const q = to.group.position.clone().setY(2.2);
    p.z += 0.9;
    q.z += 0.9;
    flyers.push({ group, curve: new THREE.QuadraticBezierCurve3(p, p.clone().lerp(q, 0.5).setY(5.2), q), t: 0 });

    const cable = cables.find((c) => (c.from === from && c.to === to) || (c.from === to && c.to === from));
    if (!cable) return;
    const light = new THREE.Group();
    put(ball(0.13), flat("#ffffff"), light, 0, 0, 0, false);
    glow(o.look(cable.to.id).main, 1.3, light);
    scene.add(light);
    flyers.push({ group: light, curve: cable.curve, t: 0, back: cable.from !== from, low: true });
  }
  function celebrate(id: Person) {
    if (o.still) return;
    const d = desk(id);
    d.jump = 1;
    const colours = [id, "emma", "sarah", "omar", "david"] as Person[];
    for (let i = 0; i < 26; i++) {
      const mesh = put(box(0.09, 0.09, 0.02, 0.005), flat(o.look(colours[i % 5]).main), scene, d.at[0], 3, d.at[1], false);
      const a = Math.random() * 6.28;
      const s = 0.8 + Math.random() * 1.6;
      bits.push({ mesh, v: V(Math.cos(a) * s, 3 + Math.random() * 2.6, Math.sin(a) * s), life: 1.9 });
    }
  }

  /* ── Camera: drag to turn, buttons to zoom, a click moves closer ── */
  const FAR = o.narrow
    ? { turn: 0, lift: 0.86, zoom: 1, x: 0, y: 0.3, z: -0.4 }
    : { turn: 0, lift: 0.72, zoom: 1, x: 0, y: 0.3, z: -0.4 };
  const now = { ...FAR };
  const goal = { ...FAR };
  let width = 1;
  let height = 1;
  let sway = 0;
  let hot: Person | null = null;
  let open: Person | null = null;
  let drag: { x: number; y: number; turn: number; lift: number; moved: number; wasHot: Person | null } | null = null;
  let dirty = 3;
  let lampPower = 2;
  let level = 0;

  function resize() {
    width = Math.max(1, o.box.clientWidth);
    height = Math.max(1, o.box.clientHeight);
    renderer.setPixelRatio(level > 0 ? 1 : Math.min(devicePixelRatio, 1.75));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    dirty = 3;
  }
  const ray = new THREE.Raycaster();
  const point = new THREE.Vector2();
  function under(e: PointerEvent): Person | null {
    const b = canvas.getBoundingClientRect();
    point.set(((e.clientX - b.left) / b.width) * 2 - 1, 1 - ((e.clientY - b.top) / b.height) * 2);
    ray.setFromCamera(point, camera);
    return (ray.intersectObjects(targets)[0]?.object.userData.id as Person) ?? null;
  }
  canvas.onpointerdown = (e) => {
    drag = { x: e.clientX, y: e.clientY, turn: goal.turn, lift: goal.lift, moved: 0, wasHot: hot };
    canvas.setPointerCapture(e.pointerId);
    canvas.style.cursor = "grabbing";
  };
  canvas.onpointermove = (e) => {
    if (drag) {
      const dx = e.clientX - drag.x;
      const dy = e.clientY - drag.y;
      drag.moved = Math.max(drag.moved, Math.hypot(dx, dy));
      if (drag.moved > 5) {
        goal.turn = drag.turn - dx * 0.006;
        if (e.pointerType === "mouse") goal.lift = Math.min(1.25, Math.max(0.28, drag.lift + dy * 0.004));
        dirty = 3;
      }
      return;
    }
    if (e.pointerType !== "mouse") return;
    const id = under(e);
    canvas.style.cursor = id ? "pointer" : "";
    if (id !== hot) o.onHover(id);
  };
  canvas.onpointerup = (e) => {
    canvas.style.cursor = "";
    if (drag && drag.moved < 6) {
      const id = under(e);
      // On a phone the first tap shows the message bubble, the second opens the panel.
      if (e.pointerType === "mouse" || !id || drag.wasHot === id) o.onPick(id);
      else o.onHover(id);
    }
    drag = null;
  };
  canvas.onpointercancel = () => {
    drag = null;
    canvas.style.cursor = "";
  };
  canvas.onpointerleave = (e) => {
    if (!drag && e.pointerType === "mouse") o.onHover(null);
  };

  /* ── Light and dark mode: the app's own colours ── */
  const tones: Tones = { dark: false, font: o.font, colour: (id) => o.look(id).main };
  function repaint() {
    const dark = (tones.dark = o.dark());
    const towards = new THREE.Color(dark ? "#16233d" : "#ffffff");
    for (const d of desks.values()) {
      const look = o.look(d.id);
      d.robot.paint(look);
      d.rug.color.set(look.main).lerp(towards, dark ? 0.55 : 0.5);
      d.ring.material.color.set(look.main);
      d.logo.color.set(look.main);
      d.logo.emissive.set(look.main);
      d.halo.material.color.set(look.main);
    }
    for (const c of cables) c.mat.color.set(o.look(c.to.id).main);
    mats.floor.color.set(dark ? "#18253f" : "#cfd9ea");
    mats.slab.color.set(dark ? "#24344f" : "#f4f7fc");
    mats.casing.color.set(dark ? "#33435f" : "#ffffff");
    mats.leg.color.set(dark ? "#3b4c6c" : "#ffffff");
    mats.chair.color.set(dark ? "#5b6f96" : "#33476b");
    sun.intensity = dark ? 0.8 : 1.75;
    sky.intensity = dark ? 0.25 : 0.3;
    scene.environmentIntensity = dark ? 0.38 : 0.5;
    lampPower = dark ? 5 : 1.4;
    dirty = 3;
  }

  /* ── Labels: normal page buttons that follow the desks ── */
  const spot = V();
  function place(el: HTMLElement, at: THREE.Object3D, x: number, y: number, z: number, ax: number, ay: number, id: Person | null) {
    spot.set(x, y, z);
    at.localToWorld(spot);
    spot.project(camera);
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    const sx = (spot.x * 0.5 + 0.5) * width;
    const sy = (-spot.y * 0.5 + 0.5) * height;
    if (id) {
      const outside = Math.abs(spot.x) > 1 || Math.abs(spot.y) > 1;
      const behindPanel = open !== null && (o.narrow ? sy > height * 0.4 : sx > width - 400);
      // Close up, a neighbour's name must not cover the person you chose.
      const inTheWay = open !== null && open !== id && Math.abs(sx - focusX) < 130;
      el.style.visibility = outside || behindPanel || inTheWay ? "hidden" : "visible";
    }
    const left = Math.max(6, Math.min(width - w - 6, sx - w * ax));
    const top = Math.max(6, Math.min(height - h - 6, sy - h * ay));
    el.style.transform = `translate(${left.toFixed(1)}px,${top.toFixed(1)}px)`;
  }

  /* ── Every picture ── */
  let focusX = 0;
  let time = 12;
  let count = 0;
  const goalHand = V();
  const typing = (s: OfficeStatus) => s === "work" || s === "plan";

  function moveDesk(d: Desk, w: Worker, n: number, dt: number, ease: number) {
    const move = o.still ? 0 : 1;
    const busy = typing(w.status);
    const beat = time + d.at[0] * 3 + d.at[1];
    const { robot: r } = d;
    const looking = hot === d.id || open === d.id;
    d.jump = Math.max(0, d.jump - dt * 0.55);
    r.group.position.y = 0.02 + (d.jump ? Math.abs(Math.sin(d.jump * Math.PI * 3)) * 0.34 * d.jump : 0);
    r.body.scale.y = 1 + Math.sin(beat * 1.8) * 0.012 * move;
    r.head.position.y = 1.98 + Math.sin(beat * 1.8) * 0.018 * move;
    const nod = busy && !looking ? 0.2 + Math.sin(beat * 0.9) * 0.05 * move : w.status === "rest" ? 0.12 : -0.06;
    const turn = looking
      ? now.turn * 0.6
      : d.id === "adam"
        ? Math.sin(time * 0.55) * 0.55 * move
        : w.status === "wait"
          ? -0.5 + Math.sin(beat * 0.6) * 0.1 * move
          : Math.sin(beat * 0.7) * 0.16 * move;
    r.head.rotation.x += (nod - r.head.rotation.x) * ease;
    r.head.rotation.y += (turn - r.head.rotation.y) * ease;
    r.head.rotation.z += ((w.status === "ask" ? 0.13 : 0) - r.head.rotation.z) * ease;
    r.show(expressionFor(w.status, looking || w.coming));
    r.eyes.scale.y = !o.still && Math.sin(beat * 1.3) > 0.985 ? 0.15 : 1;
    for (const a of r.arms) {
      goalHand.set(a.side * 0.27, 1.03, 0.8);
      if (busy && move) {
        goalHand.y += Math.max(0, Math.sin(time * 15 + (a.side > 0 ? 2 : 0) + d.at[0])) * 0.075;
        goalHand.x += Math.sin(time * 3.1 + a.side) * 0.05;
      }
      if (w.status === "ask" && a.side > 0) goalHand.set(0.86 + Math.sin(time * 6) * 0.1 * move, 2.35, 0.2);
      if (w.status === "done") goalHand.set(a.side * 0.82, 1.95 + Math.sin(time * 9) * 0.06 * move, 0.25);
      if (w.status === "rest") goalHand.set(a.side * 0.42, 1.03, 0.6);
      if (w.status === "wait" && a.side > 0) goalHand.set(0.2, 1.52, 0.5);
      a.at.lerp(goalHand, o.still ? 1 : Math.min(1, dt * 14));
      limb(a.tube, a.shoulder, a.at);
      a.hand.position.copy(a.at);
    }
    const shut = w.status === "rest" && !w.coming;
    d.lid.rotation.x += ((shut ? -1.5 : 0.24) - d.lid.rotation.x) * ease;
    const light = busy ? lampPower + Math.sin(time * 7 + d.at[0]) * 0.35 * move : shut ? 0 : lampPower * 0.6;
    d.lamp.intensity += (light - d.lamp.intensity) * ease;
    d.logo.emissiveIntensity = shut ? 0.1 : 1.3;
    // Close up, a screen standing in front of the person you chose folds away.
    const blocks = open !== null && open !== d.id && d.at[1] > desk(open).at[1];
    d.pop += ((shut || blocks ? 0 : 1) - d.pop) * ease;
    const { mesh } = d.screen;
    mesh.visible = d.pop > 0.03;
    mesh.scale.setScalar(Math.max(0.001, d.pop));
    mesh.position.y = 2.78 + Math.sin(beat * 1.1) * 0.05 * move;
    mesh.quaternion.copy(d.group.quaternion).invert().multiply(camera.quaternion);
    if (mesh.visible && (o.still || (count + n * 2) % 8 === 0)) d.screen.draw(w, o.state(), time, tones, o.words);
    const full = d.id === "adam" || w.status === "done" ? 1 : w.status === "rest" || w.status === "wait" ? 0 : w.progress;
    d.shown += (full - d.shown) * ease;
    d.ring.geometry.setDrawRange(0, Math.floor((d.ringMax / 48) * d.shown) * 48);
    d.halo.material.opacity = busy || w.status === "ask" ? 0.55 + Math.sin(time * 5 + d.at[0]) * 0.3 * move : 0.15;
    const tag = o.tag(d.id);
    if (tag) place(tag, d.inner, 0, 0.2, ISLAND - 0.12, 0.5, 0.5, d.id);
  }

  function step(dt: number) {
    if (!o.still) time += dt;
    count++;
    const ease = o.still ? 1 : 1 - Math.exp(-dt * 4.2);
    for (const k of Object.keys(now) as (keyof typeof now)[]) now[k] += (goal[k] - now[k]) * ease;
    sway += ((o.still || open || drag ? 0 : Math.sin(time * 0.16) * 0.12) - sway) * ease;
    const half = Math.tan((camera.fov * Math.PI) / 360);
    const fit = o.narrow
      ? Math.max(6.6 / (half * camera.aspect), 8 / half) * (0.8 + 0.2 * now.zoom)
      : Math.max(9.2 / (half * Math.min(camera.aspect, 3)), 6.4 / half);
    const far = fit * now.zoom;
    const turn = now.turn + sway;
    camera.position.set(
      now.x + Math.sin(turn) * Math.cos(now.lift) * far,
      now.y + Math.sin(now.lift) * far,
      now.z + Math.cos(turn) * Math.cos(now.lift) * far,
    );
    camera.lookAt(now.x, now.y, now.z);
    // Leave room for the side panel (or, on a phone, the panel at the bottom).
    const beside = open ? Math.max(0, Math.min(1, (1 - now.zoom) / 0.5)) : 0;
    camera.setViewOffset(width, height, o.narrow ? 0 : 188 * beside, o.narrow ? height * 0.24 * beside : -10 * beside, width, height);
    camera.updateMatrixWorld();

    if (open) focusX = (spot.setFromMatrixPosition(desk(open).group.matrixWorld).project(camera).x * 0.5 + 0.5) * width;
    const { workers, links } = o.state();
    const linked = new Set(links.map(([a, b]) => between(a, b)));
    const by = new Map(workers.map((w) => [w.id, w]));
    workers.forEach((w, n) => moveDesk(desk(w.id), w, n, dt, ease));

    for (const c of cables) {
      const to = by.get(c.to.id)!;
      const direct = c.from.id !== "adam";
      const lit = to.coming || (direct ? to.status === "wait" : ["work", "ask", "wait"].includes(to.status));
      const inFocus = !hot || hot === "adam" || c.to.id === hot || c.from.id === hot;
      const opacity = direct && !lit ? (linked.has(c) ? 0.12 : 0) : (lit ? 1 : 0.3) * (inFocus ? 1 : 0.2);
      c.mat.opacity += (opacity - c.mat.opacity) * ease;
      for (const m of c.meshes) m.visible = !direct || c.mat.opacity > 0.02;
      if (lit && !o.still) c.texture.offset.x -= dt * 1.1;
    }
    for (let i = flyers.length; i--; ) {
      const f = flyers[i];
      f.t += dt / 1.5;
      if (f.t >= 1) {
        drop(f.group);
        flyers.splice(i, 1);
        continue;
      }
      const t = f.t * f.t * (3 - 2 * f.t);
      f.curve.getPoint(f.back ? 1 - t : t, f.group.position);
      if (f.low) f.group.position.y += 0.1;
      else {
        f.group.quaternion.copy(camera.quaternion);
        f.group.rotateZ(Math.sin(f.t * 6.3) * 0.25);
        f.group.scale.setScalar(Math.min(1, Math.sin(f.t * Math.PI) * 2.4));
      }
    }
    for (let i = bits.length; i--; ) {
      const b = bits[i];
      b.life -= dt;
      b.v.y -= 7 * dt;
      b.mesh.position.addScaledVector(b.v, dt);
      b.mesh.rotation.x += dt * 7;
      b.mesh.rotation.y += dt * 5;
      b.mesh.scale.setScalar(Math.max(0.001, Math.min(1, b.life)));
      if (b.life <= 0) {
        drop(b.mesh);
        bits.splice(i, 1);
      }
    }
    const bubble = o.bubble();
    if (hot && bubble) place(bubble, desk(hot).inner, 0.35, 3.05, 0.2, 0, 1, null);
    renderer.render(scene, camera);
  }

  /* ── The loop: stops when the tab is hidden or the office is scrolled away, and lowers the detail
        on a device that cannot keep up ── */
  let frame = 0;
  let last = 0;
  let onScreen = true;
  let slow = 0;
  let samples = 0;
  let skip = false;
  function lowerDetail() {
    level++;
    canvas.dataset.detail = String(level);
    if (level === 1) resize();
    else if (level === 2) {
      sun.shadow.mapSize.set(1024, 1024);
      sun.shadow.map?.dispose();
      sun.shadow.map = null;
      for (const d of desks.values()) d.lamp.visible = false;
    }
    // Level 3: every second picture (see loop).
  }
  function loop(t: number) {
    frame = requestAnimationFrame(loop);
    if (document.hidden || !onScreen) {
      last = t;
      return;
    }
    if (o.still) {
      if (dirty <= 0) return;
      dirty--;
      step(1 / 60);
      return;
    }
    skip = level >= 3 && !skip;
    if (skip) return;
    const gap = (t - last) / 1000;
    last = t;
    if (gap < 0.25 && level < 3 && count > 60) {
      slow += gap;
      if (++samples === SAMPLE) {
        if (slow / SAMPLE > SLOW_FRAME) lowerDetail();
        slow = samples = 0;
      }
    }
    step(Math.min(0.05, gap));
  }
  const lost = (e: Event) => {
    e.preventDefault();
    o.onLost();
  };
  canvas.addEventListener("webglcontextlost", lost);
  canvas.dataset.detail = "0";
  const sizes = new ResizeObserver(resize);
  sizes.observe(o.box);
  const views = new IntersectionObserver((e) => {
    onScreen = e[e.length - 1].isIntersecting;
    dirty = 3;
  });
  views.observe(o.box);
  resize();
  repaint();
  frame = requestAnimationFrame((t) => {
    last = t;
    loop(t);
  });

  return {
    hover(id) {
      hot = id;
      dirty = 3;
    },
    focus(id) {
      open = id;
      Object.assign(goal, id ? { x: desk(id).at[0], y: 1.7, z: desk(id).at[1] + 0.3, zoom: id === "adam" ? 0.52 : 0.46, lift: 0.42 } : FAR);
      dirty = 3;
    },
    zoom(factor) {
      goal.zoom = Math.min(1.25, Math.max(0.38, goal.zoom * factor));
      dirty = 3;
    },
    home() {
      Object.assign(goal, FAR);
      dirty = 3;
    },
    handOver,
    celebrate,
    refresh() {
      dirty = 3;
    },
    repaint,
    dispose() {
      cancelAnimationFrame(frame);
      sizes.disconnect();
      views.disconnect();
      canvas.removeEventListener("webglcontextlost", lost);
      disposeAll(scene);
      sheet.dispose();
      glowMap.dispose();
      dashes.dispose();
      surroundings.dispose();
      pmrem.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.remove();
    },
  };
}
