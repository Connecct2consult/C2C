import { describe, expect, it } from "vitest";
import { firstSentence, shorten } from "../summary";

describe("firstSentence", () => {
  it("takes the first sentence under the Summary heading", () => {
    const work = "## Calculations\n48 / 6 = 8\n\n## Summary\nThe office is open 9 hours a day. It closes on Sunday.\n\n## Figures\nx";
    expect(firstSentence(work)).toBe("The office is open 9 hours a day.");
  });

  it("starts with the first real sentence when there is no Summary, as in a final answer", () => {
    expect(firstSentence("# Opening hours\n\n**Answer:** Open from 8:30 to 17:30. More below.\n\nPrepared by David (Finance AI)")).toBe(
      "Open from 8:30 to 17:30.",
    );
  });

  it("does not stop at a decimal point or a common short form", () => {
    expect(firstSentence("## Summary\nMargin rose to 12.5% vs. 10.1% in Q1. Good.")).toBe("Margin rose to 12.5% vs. 10.1% in Q1.");
    expect(firstSentence("It opens at 9 a.m. Monday to Friday. Closed on Sunday.")).toBe("It opens at 9 a.m. Monday to Friday.");
  });

  it("drops Markdown, list marks, links and source marks", () => {
    expect(firstSentence("## Summary\n- **Maple Street** opens at [8:30](https://x.example) [hours.txt, Page 1]. Next.")).toBe(
      "Maple Street opens at 8:30.",
    );
  });

  it("skips tables and sign-offs, and gives nothing when there is no sentence", () => {
    expect(firstSentence("| a | b |\n|---|---|\n| 1 | 2 |\n\nPrepared by Finance AI")).toBeNull();
    expect(firstSentence("")).toBeNull();
    expect(firstSentence(null)).toBeNull();
  });
});

describe("shorten", () => {
  it("cuts at a whole word", () => {
    expect(shorten("When does the Maple Street office open", 25)).toBe("When does the Maple…");
    expect(shorten("Short text", 25)).toBe("Short text");
  });

  it("tidies a title that was already cut in the middle of a word", () => {
    expect(shorten("How many hours is it op…", 100)).toBe("How many hours is it…");
    expect(shorten("How many hours is it op...", 100)).toBe("How many hours is it…");
  });

  it("cuts one very long word rather than showing nothing", () => {
    expect(shorten("a".repeat(50), 10)).toBe(`${"a".repeat(9)}…`);
  });
});
