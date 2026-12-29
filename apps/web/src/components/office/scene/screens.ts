import * as THREE from "three";
import type { OfficeState, Worker } from "@/lib/office/types";
import { flat } from "./kit";

/** The floating screen beside each desk: a moving sketch of the kind of work being done. The only
 *  words on it are the job's title and the team's names. */

export type ScreenWords = { plan: string; waiting: string };
export type Tones = { dark: boolean; font: string; colour: (id: Worker["id"]) => string };

const W = 384;
const H = 248;

export function buildScreen() {
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1.86, 1.2), flat("#ffffff", { map: texture, transparent: true }));
  mesh.renderOrder = 3;
  const x = canvas.getContext("2d")!;

  const bar = (left: number, top: number, w: number, h: number, fill: string) => {
    x.fillStyle = fill;
    x.beginPath();
    x.roundRect(left, top, Math.max(0, w), h, Math.min(8, h / 2));
    x.fill();
  };

  function draw(w: Worker, state: OfficeState, t: number, tones: Tones, words: ScreenWords) {
    const main = tones.colour(w.id);
    const grey = tones.dark ? "#3a4a6b" : "#d5dce8";
    const ink = tones.dark ? "#eef1f6" : "#142b50";
    x.clearRect(0, 0, W, H);
    x.fillStyle = tones.dark ? "#16233df2" : "#fffffff5";
    x.beginPath();
    x.roundRect(4, 4, W - 8, H - 8, 26);
    x.fill();
    x.lineWidth = 5;
    x.strokeStyle = main;
    x.stroke();
    x.fillStyle = ink;
    x.font = `600 22px ${tones.font}`;
    x.fillText(w.job ? w.job.title.slice(0, 26) : w.id === "adam" ? words.plan : words.waiting, 28, 44);

    switch (w.id) {
      case "sarah": {
        bar(28, 64, 118, 92, `${main}55`);
        x.fillStyle = main;
        x.beginPath();
        x.arc(68, 100, 14, 0, 7);
        x.fill();
        x.beginPath();
        for (const [px, py] of [[34, 150], [82, 112], [104, 130], [122, 116], [140, 150]]) x.lineTo(px, py);
        x.fill();
        const typed = (t * 70) % 1500;
        [180, 150, 170, 300, 320, 250].forEach((len, i) => {
          const after = [0, 180, 330, 500, 800, 1120][i];
          bar(i < 3 ? 164 : 28, i < 3 ? 70 + i * 28 : 172 + (i - 3) * 22, Math.min(len, Math.max(0, typed - after)), 11, grey);
        });
        break;
      }
      case "david":
        for (let i = 0; i < 6; i++) {
          const y = 66 + i * 28;
          const ticked = (t * 0.9) % 8 > i;
          bar(28, y, 150 - i * 9, 11, grey);
          bar(230, y, 70 - (i % 3) * 12, 11, ticked ? main : grey);
          if (!ticked) continue;
          x.strokeStyle = main;
          x.beginPath();
          x.moveTo(326, y + 4);
          x.lineTo(334, y + 12);
          x.lineTo(350, y - 4);
          x.stroke();
        }
        break;
      case "omar": {
        x.strokeStyle = grey;
        x.lineWidth = 2;
        for (let i = 0; i < 4; i++) {
          x.beginPath();
          x.moveTo(28, 80 + i * 42);
          x.lineTo(354, 80 + i * 42);
          x.stroke();
        }
        const drawn = w.status === "work" ? Math.min(1, (t * 0.22) % 1.35) : 0.3;
        [main, "#d26061"].forEach((c, q) => {
          x.strokeStyle = c;
          x.lineWidth = q ? 4 : 7;
          x.setLineDash(q ? [10, 9] : []);
          x.beginPath();
          for (let i = 0; i <= 40 * drawn; i++) x.lineTo(28 + i * 8.1, 190 - i * (q ? 1.4 : 2.5) - Math.sin(i * 0.42 + q) * 14);
          x.stroke();
        });
        x.setLineDash([]);
        break;
      }
      case "maya": {
        const now = Math.floor(t * 0.8) % 3;
        for (let i = 0; i < 3; i++) {
          const left = 28 + i * 112;
          const c = i === now ? main : grey;
          x.fillStyle = i === now ? `${main}3a` : `${grey}66`;
          x.beginPath();
          x.roundRect(left, 64, 100, 156, 14);
          x.fill();
          bar(left + 14, 80, 60, 11, c);
          for (let j = 0; j < 3; j++) bar(left + 14, 108 + j * 32, 72 * (0.4 + ((i * 7 + j * 5) % 6) / 10), 16, c);
        }
        break;
      }
      case "emma": {
        bar(28, 64, 210, 12, grey);
        bar(28, 90, 150, 12, grey);
        if (w.status === "ask") {
          x.fillStyle = main;
          x.font = `650 92px ${tones.font}`;
          x.fillText("?", 168, 212 + Math.sin(t * 4) * 5);
          break;
        }
        const typed = (t * 80) % 1000;
        [320, 290, 190].forEach((len, i) => bar(28, 124 + i * 24, Math.min(len, Math.max(0, typed - i * 300)), 11, grey));
        bar(262, 198, 92, 28, main);
        break;
      }
      case "adam":
        state.workers.filter((b) => b.id !== "adam").forEach((b, i) => {
          const y = 64 + i * 34;
          const c = tones.colour(b.id);
          x.fillStyle = c;
          x.beginPath();
          x.arc(40, y + 10, 10, 0, 7);
          x.fill();
          bar(64, y + 4, 220, 12, grey);
          bar(64, y + 4, 220 * (b.status === "done" ? 1 : b.progress), 12, c);
          x.fillStyle = ink;
          x.font = `500 17px ${tones.font}`;
          x.fillText(b.name.slice(0, 7), 302, y + 16);
        });
        break;
    }
    texture.needsUpdate = true;
  }
  return { mesh, draw };
}
