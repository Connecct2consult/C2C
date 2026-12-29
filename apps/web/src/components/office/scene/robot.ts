import * as THREE from "three";
import { type Person, faceLook } from "@/lib/faces";
import type { OfficeStatus } from "@/lib/office/types";
import { type Look, V, arc, ball, box, flat, gloss, pill, put, std, tube } from "./kit";

/** The 3D robot of an AI employee. Same face, colours and detail as its picture
 *  (components/app/agent-bot.tsx): coloured rounded head, dark screen, glowing eyes, antenna and
 *  one accessory. Change both together. */

type Arm = { side: -1 | 1; tube: THREE.Mesh; hand: THREE.Mesh; shoulder: THREE.Vector3; at: THREE.Vector3 };
type Expression = "open" | "happy" | "flat" | "asking" | "aside";
export type Robot = {
  group: THREE.Group;
  body: THREE.Group;
  head: THREE.Group;
  arms: Arm[];
  eyes: THREE.Group;
  show(e: Expression): void;
  paint(look: Look): void;
};

const FACE_Z = 0.475;

export function expressionFor(status: OfficeStatus, looking: boolean): Expression {
  if (status === "done") return "happy";
  if (status === "ask") return "asking";
  if (status === "wait") return "aside";
  return status === "rest" && !looking ? "flat" : "open";
}

export function buildRobot(face: string, look: Look): Robot {
  const { who, second } = faceLook(face);
  const mats = {
    main: gloss(look.main),
    deep: gloss(look.deep),
    line: std(look.line),
    white: gloss("#ffffff"),
    screen: gloss(look.screen, { roughness: 0.12 }),
    glow: flat(look.glow),
    haze: flat(look.glow, { transparent: true, opacity: 0.25 }),
    tip: std(look.main, { emissive: look.main, emissiveIntensity: 1.2 }),
    coral: std("#d26061"),
  };
  const group = new THREE.Group();
  const body = new THREE.Group();
  const head = new THREE.Group();
  head.position.y = 1.98;
  group.add(body, head);

  put(new THREE.CapsuleGeometry(0.4, 0.38, 10, 28), mats.deep, body, 0, 1.12, 0).scale.z = 0.85;
  put(ball(0.19), mats.deep, body, 0, 1.56, 0);
  put(box(1.12, 0.9, 0.86, 0.34), mats.main, head);
  put(box(0.86, 0.62, 0.2, 0.1), mats.screen, head, 0, -0.01, 0.36);
  for (const s of [-1, 1]) put(tube(0.17, 0.17, 0.12), mats.deep, head, s * 0.58, 0, 0).rotation.z = Math.PI / 2;
  put(tube(0.028, 0.028, 0.24, 10), mats.deep, head, 0, 0.53, 0);
  put(ball(0.085), mats.tip, head, 0, 0.69, 0);

  const groups = {} as Record<Expression, THREE.Group>;
  const expression = (e: Expression, draw: (g: THREE.Group) => void) => {
    const g = (groups[e] = new THREE.Group());
    draw(g);
    for (const o of g.children) o.scale.z = 0.35;
    head.add(g);
  };
  const eyes = new THREE.Group();
  const lit = (g: THREE.BufferGeometry, parent: THREE.Object3D, x: number, y: number, m: THREE.Material = mats.glow) =>
    put(g, m, parent, x, y, FACE_Z, false);
  const mouth = (g: THREE.Group, r: number, y: number) => {
    lit(arc(r, 0.02), g, 0, y).rotation.z = Math.PI;
  };
  expression("open", (g) => {
    for (const s of [-1, 1]) {
      lit(pill(0.1, 0.09), eyes, s * 0.19, 0.03, mats.haze).scale.z = 0.2;
      lit(pill(0.062, 0.09), eyes, s * 0.19, 0.03).scale.z = 0.35;
    }
    mouth(g, 0.08, -0.14);
  });
  groups.open.add(eyes);
  eyes.scale.z = 1;
  expression("happy", (g) => {
    for (const s of [-1, 1]) lit(arc(0.1, 0.032), g, s * 0.2, 0);
    mouth(g, 0.11, -0.12);
  });
  expression("flat", (g) => {
    for (const s of [-1, 1]) lit(pill(0.03, 0.14), g, s * 0.19, 0).rotation.z = Math.PI / 2;
  });
  expression("asking", (g) => {
    for (const s of [-1, 1]) lit(ball(0.095), g, s * 0.19, 0.04);
    lit(ball(0.05), g, 0, -0.18);
  });
  expression("aside", (g) => {
    for (const s of [-1, 1]) lit(pill(0.062, 0.08), g, s * 0.19 + 0.06, 0.06);
    lit(pill(0.02, 0.1), g, 0, -0.17).rotation.z = Math.PI / 2;
  });

  const arms = ([-1, 1] as const).map((side): Arm => {
    const shoulder = V(side * 0.44, 1.34, 0.05);
    put(ball(0.15), mats.deep, group, shoulder.x, shoulder.y, shoulder.z);
    return { side, tube: put(tube(0.095, 0.095, 1, 16), mats.deep, group), hand: put(ball(0.145), mats.main, group), shoulder, at: V(side * 0.3, 1.03, 0.62) };
  });

  accessory(who, second, { body, head, group }, mats);

  return {
    group, body, head, arms, eyes,
    show(e) {
      for (const k of Object.keys(groups) as Expression[]) groups[k].visible = k === e;
    },
    paint(l) {
      mats.main.color.set(l.main);
      mats.deep.color.set(l.deep);
      mats.line.color.set(l.line);
      mats.screen.color.set(l.screen);
      mats.glow.color.set(l.glow);
      mats.haze.color.set(l.glow);
      mats.tip.color.set(l.main);
      mats.tip.emissive.set(l.main);
    },
  };
}

type Mats = Record<"main" | "deep" | "line" | "white" | "screen" | "glow" | "coral", THREE.Material>;

function accessory(who: Person, second: boolean, at: { body: THREE.Group; head: THREE.Group; group: THREE.Group }, m: Mats) {
  const { body, head, group } = at;
  switch (who) {
    case "adam": {
      // White collar and coral tie; the second look has a tie in his own colour and no collar.
      for (const s of second ? [] : [-1, 1]) {
        const c = put(box(0.26, 0.13, 0.07, 0.03), m.white, body, s * 0.13, 1.5, 0.3);
        c.rotation.z = s * 0.5;
      }
      put(tube(0.06, 0.09, 0.11, 4), second ? m.main : m.coral, body, 0, 1.43, 0.39).rotation.x = -0.2;
      put(tube(0.07, 0.12, 0.36, 4), second ? m.main : m.coral, body, 0, 1.2, 0.4).scale.z = 0.4;
      break;
    }
    case "maya": {
      // Magnifying glass; the second look holds it before one eye.
      if (second) {
        put(arc(0.25, 0.045, Math.PI * 2), m.main, head, 0.2, 0.03, 0.56);
        put(tube(0.05, 0.05, 0.3, 12), m.main, head, 0.45, -0.28, 0.56).rotation.z = 0.7;
        break;
      }
      const g = new THREE.Group();
      put(arc(0.2, 0.045, Math.PI * 2), m.deep, g, 0, 0.3, 0);
      put(tube(0.19, 0.19, 0.03), m.white, g, 0, 0.3, 0).rotation.x = Math.PI / 2;
      put(tube(0.045, 0.045, 0.26, 12), m.deep, g, 0, -0.03, 0);
      g.position.set(0.7, 1.4, 0.62);
      g.rotation.set(-0.35, 0, 0.6);
      group.add(g);
      break;
    }
    case "sarah": {
      // Big headphones; the second look has them in her own colour.
      put(arc(0.64, 0.06), second ? m.main : m.line, head, 0, 0.06, 0).scale.y = 0.86;
      for (const s of [-1, 1]) {
        put(tube(0.27, 0.27, 0.17), second ? m.main : m.line, head, s * 0.64, 0, 0).rotation.z = Math.PI / 2;
        put(tube(0.15, 0.15, 0.04), second ? m.white : m.main, head, s * 0.74, 0, 0).rotation.z = Math.PI / 2;
      }
      break;
    }
    case "david": {
      // Round white glasses; the second look has them in his own colour.
      const frame = second ? m.main : m.white;
      for (const s of [-1, 1]) {
        put(arc(0.185, 0.03, Math.PI * 2), frame, head, s * 0.205, 0.03, 0.5);
        put(box(0.16, 0.035, 0.035, 0.012), frame, head, s * 0.46, 0.06, 0.46).rotation.y = s * 0.5;
      }
      put(box(0.07, 0.035, 0.035, 0.012), frame, head, 0, 0.05, 0.51);
      break;
    }
    case "omar": {
      // Round white badge with a small chart; the second look has a square one with a rising line.
      const g = new THREE.Group();
      g.position.set(0.44, -0.42, 0.5);
      head.add(g);
      if (second) {
        put(box(0.46, 0.46, 0.06, 0.03), m.white, g);
        put(box(0.4, 0.4, 0.06, 0.03), m.main, g, 0, 0, 0.012);
        for (const [x, y, turn, long] of [[-0.09, -0.04, 0.85, 0.15], [0.09, 0.03, 0.95, 0.2]]) {
          put(box(long, 0.045, 0.03, 0.012), m.white, g, x, y, 0.05).rotation.z = turn;
        }
        break;
      }
      put(tube(0.25, 0.25, 0.05), m.white, g).rotation.x = Math.PI / 2;
      put(arc(0.25, 0.028, Math.PI * 2), m.deep, g);
      [0.12, 0.19, 0.26].forEach((h, i) => put(box(0.07, h, 0.04, 0.012), m.deep, g, -0.1 + i * 0.1, -0.13 + h / 2, 0.04));
      break;
    }
    case "emma": {
      // Headset with a microphone; the second look has it in her own colour.
      const set = second ? m.main : m.line;
      put(arc(0.62, 0.04), set, head, 0, 0.05, 0).scale.y = 0.86;
      put(tube(0.2, 0.2, 0.15), set, head, 0.63, 0, 0).rotation.z = Math.PI / 2;
      const boom = new THREE.QuadraticBezierCurve3(V(0.64, -0.08, 0.08), V(0.66, -0.46, 0.4), V(0.2, -0.42, 0.56));
      put(new THREE.TubeGeometry(boom, 20, 0.028, 8), set, head);
      put(pill(0.06, 0.08), set, head, 0.17, -0.42, 0.56).rotation.z = Math.PI / 2;
      break;
    }
  }
}
