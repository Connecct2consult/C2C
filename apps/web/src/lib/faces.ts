import type { RosterState } from "./roster";

/** The faces of the AI employees. Each one is a robot drawn in code (small places and the cards)
 *  and an AI-made photo of an invented person (the employee's own page), always marked "AI".
 *  "maya-2" is Maya's second look. The API keeps the same list (modules/team/names.py). */
export const PEOPLE = ["adam", "maya", "sarah", "david", "omar", "emma"] as const;
export type Person = (typeof PEOPLE)[number];
export const FACES: readonly string[] = PEOPLE.flatMap((p) => [p, `${p}-2`]);

export function faceLook(face: string): { who: Person; second: boolean } {
  const known = FACES.includes(face) ? face : "adam";
  return { who: known.split("-")[0] as Person, second: known.endsWith("-2") };
}

/** What an owner can choose for one employee: the face it has, its other look, then every face no
 *  other employee uses now, so two employees never look the same by accident. */
export function faceChoices(team: readonly { key: string; face: string }[], key: string): string[] {
  const own = team.find((m) => m.key === key)?.face ?? "adam";
  const used = new Set(team.filter((m) => m.key !== key).map((m) => m.face));
  const { who } = faceLook(own);
  const free = FACES.filter((f) => f !== own && !used.has(f));
  return [own, ...free.filter((f) => faceLook(f).who === who), ...free.filter((f) => faceLook(f).who !== who)];
}

export type Pose = "resting" | "working" | "happy" | "asking" | "waiting";
const POSES: Record<RosterState, Pose> = {
  idle: "resting", soon: "resting", working: "working", done: "happy", waiting: "asking", next: "waiting",
};
export const poseFor = (state: RosterState): Pose => POSES[state];
