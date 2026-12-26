import { expect, test } from "vitest";
import { usageDays } from "../tasks";

test("each day shows its AI work and what was really charged, newest first", () => {
  const work = [
    { key: "2026-12-24", calls: 4 },
    { key: "2026-12-25", calls: 40 },
  ];
  const charged = [
    { key: "2026-12-24", credits: 1.5 },
    { key: "2026-12-26", credits: 0.4 },
  ];
  expect(usageDays(work, charged)).toEqual([
    { key: "2026-12-26", calls: 0, credits: 0.4 },
    { key: "2026-12-25", calls: 40, credits: 0 },
    { key: "2026-12-24", calls: 4, credits: 1.5 },
  ]);
});
