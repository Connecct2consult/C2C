import { describe, expect, it } from "vitest";
import messages from "../../../messages/en.json";
import { OfficeStory, type StoryWords } from "../office/story";
import type { OfficeEvent } from "../office/types";

const words = messages.office.story as StoryWords;
const story = () => new OfficeStory(words, { random: () => 0, now: () => 0 });
const get = (s: OfficeStory, id: string) => s.getState().workers.find((w) => w.id === id)!;
const run = (s: OfficeStory, seconds: number, until?: () => boolean) => {
  for (let t = 0; t < seconds && !until?.(); t += 0.25) s.advance(0.25);
};

describe("the example office on the website", () => {
  it("opens with people working, one question, one waiting for another, and nobody who is not built yet", () => {
    const s = story();
    expect(s.getState().workers.map((w) => `${w.id}:${w.status}`)).toEqual([
      "adam:plan", "maya:ask", "omar:wait", "sarah:work", "david:work", "emma:rest",
    ]);
    expect(get(s, "omar").waitsFor).toBe("david");
    expect(s.getState().asks).toMatchObject([{ by: "maya", text: words.workers.maya.jobs[0].question }]);
    expect(get(s, "emma").soon).toBe(true);
  });

  it("answers its own question and carries on", () => {
    const s = story();
    run(s, 15, () => get(s, "maya").status === "work");
    expect(get(s, "maya").status).toBe("work");
    expect(s.getState().asks).toEqual([]);
    run(s, 60, () => get(s, "maya").status === "done");
    expect(get(s, "maya").finished?.result).toBe(words.workers.maya.jobs[0].result);
  });

  it("starts the waiting employee when the work it needs is finished", () => {
    const s = story();
    const events: OfficeEvent[] = [];
    s.onEvent((e) => events.push(e));
    run(s, 60, () => get(s, "david").status === "done");
    expect(events).toContainEqual({ type: "handOver", from: "david", to: "adam" });
    expect(events).toContainEqual({ type: "handOver", from: "david", to: "omar" });
    run(s, 3);
    expect(get(s, "omar").status).toBe("work");
  });

  it("goes on by itself, and Emma never works", () => {
    const s = story();
    const seen = new Set<string>();
    s.subscribe(() => s.getState().workers.forEach((w) => seen.add(`${w.id}:${w.status}`)));
    run(s, 300);
    for (const x of ["maya:done", "omar:done", "sarah:done", "david:rest"]) expect(seen).toContain(x);
    expect([...seen].filter((x) => x.startsWith("emma"))).toEqual(["emma:rest"]);
  });

  it("gives a new state object on every change and none when nothing changed", () => {
    const s = story();
    const before = s.getState();
    s.advance(0.01);
    expect(s.getState()).toBe(before);
    run(s, 5);
    expect(s.getState()).not.toBe(before);
  });
});
