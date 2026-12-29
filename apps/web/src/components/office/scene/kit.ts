import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

/** Small building blocks for the 3D office. */

/** An employee's colours: the same ones as its picture (.bot-* in globals.css). */
export type Look = { main: string; deep: string; glow: string; line: string; shell: string; screen: string };

export const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
export const std = (color: THREE.ColorRepresentation, o: THREE.MeshStandardMaterialParameters = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness: 0.55, ...o });
export const gloss = (color: THREE.ColorRepresentation, o: THREE.MeshPhysicalMaterialParameters = {}) =>
  new THREE.MeshPhysicalMaterial({ color, roughness: 0.28, clearcoat: 1, clearcoatRoughness: 0.15, ...o });
/** A colour that light does not change: eyes, rings, cables. */
export const flat = (color: THREE.ColorRepresentation, o: THREE.MeshBasicMaterialParameters = {}) =>
  new THREE.MeshBasicMaterial({ color, toneMapped: false, ...o });

export const ball = (r: number) => new THREE.SphereGeometry(r, 28, 20);
export const tube = (top: number, bottom: number, h: number, n = 36) => new THREE.CylinderGeometry(top, bottom, h, n);
export const box = (w: number, h: number, d: number, r = 0.06) => new RoundedBoxGeometry(w, h, d, 4, r);
export const pill = (r: number, h: number) => new THREE.CapsuleGeometry(r, h, 6, 14);
export const arc = (r: number, thick: number, angle = Math.PI) => new THREE.TorusGeometry(r, thick, 12, 40, angle);

export function put(g: THREE.BufferGeometry, m: THREE.Material, parent: THREE.Object3D, x = 0, y = 0, z = 0, shadow = true) {
  const o = new THREE.Mesh(g, m);
  o.position.set(x, y, z);
  o.castShadow = o.receiveShadow = shadow;
  parent.add(o);
  return o;
}

/** Stretches a one-unit tube between two points (arms). */
export function limb(m: THREE.Object3D, a: THREE.Vector3, b: THREE.Vector3) {
  m.position.copy(a).add(b).multiplyScalar(0.5);
  m.scale.y = a.distanceTo(b);
  m.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
}

export function canvasTexture(w: number, h: number, draw: (g: CanvasRenderingContext2D) => void) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  draw(c.getContext("2d")!);
  return new THREE.CanvasTexture(c);
}

/** Frees everything a scene holds on the graphics chip. */
export function disposeAll(root: THREE.Object3D) {
  root.traverse((o) => {
    if (!(o instanceof THREE.Mesh || o instanceof THREE.Sprite)) return;
    o.geometry.dispose();
    for (const m of [o.material].flat() as (THREE.Material & { map?: THREE.Texture | null })[]) {
      m.map?.dispose();
      m.dispose();
    }
  });
}
