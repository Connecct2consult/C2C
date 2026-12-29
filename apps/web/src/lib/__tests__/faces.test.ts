import { describe, expect, it } from "vitest";
import { FACES, faceChoices, faceLook, poseFor } from "../faces";

const team = ["adam", "maya", "sarah", "david", "omar", "emma"].map((face) => ({ key: face, face }));

describe("faces", () => {
  it("offers a person's own face, its second look and other free ones, never a colleague's", () => {
    const choices = faceChoices(team, "david");
    expect(choices.slice(0, 2)).toEqual(["david", "david-2"]);
    expect(choices).toHaveLength(7);
    for (const used of ["adam", "maya", "sarah", "omar", "emma"]) expect(choices).not.toContain(used);
  });

  it("frees a face once a colleague changes it", () => {
    const changed = team.map((m) => (m.key === "maya" ? { ...m, face: "maya-2" } : m));
    expect(faceChoices(changed, "david")).toContain("maya");
    expect(faceChoices(changed, "david")).not.toContain("maya-2");
  });

  it("reads who a face is and which look; an unknown one falls back to the first", () => {
    expect(faceLook("omar-2")).toEqual({ who: "omar", second: true });
    expect(faceLook("sarah")).toEqual({ who: "sarah", second: false });
    expect(faceLook("dragon")).toEqual({ who: "adam", second: false });
    expect(FACES).toHaveLength(12);
  });

  it("has one desk pose for each thing an employee can be doing", () => {
    expect(["idle", "soon", "working", "done", "waiting", "next"].map((s) => poseFor(s as never))).toEqual([
      "resting", "resting", "working", "happy", "asking", "waiting",
    ]);
  });
});
