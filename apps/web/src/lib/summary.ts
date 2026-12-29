/** The short result shown on a team card, taken from the AI employee's own finished work. Nothing is
 *  written by an AI here: it is the first sentence of the text that is already saved. */

const SUMMARY_HEADING = /^#{1,6}\s*\**\s*summary\s*\**:?\s*$/i;
const HEADING = /^#{1,6}\s/;
const SKIP = /^(\||```|-{3,}$|\*{3,}$|_{3,}$|\W*prepared by\b)/i;
const LIST_MARK = /^(?:[-*+]|\d+[.)])\s+/;
/** Short forms whose full stop does not end a sentence. */
const SHORT_FORM = /(?:^|[\s(])(?:[a-z]|[ap]\.m|e\.g|i\.e|vs|approx|incl|excl|no|st|mr|mrs|ms|dr|inc|ltd|co|etc)\.\s*$/i;

function plain(line: string): string {
  return line
    .replace(/^>\s*/, "")
    .replace(LIST_MARK, "")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/\s*\[[^\]]*\]/g, "") // source marks such as [handbook.txt, Page 2]
    .replace(/\*\*|__|`/g, "")
    .replace(/(^|\s)[*_](\S[^*_]*)[*_](?=\W|$)/g, "$1$2")
    .replace(/^(?:answer|summary)\s*:\s*/i, "")
    .trim();
}

/** The first paragraph or list item with words in it. */
function firstText(lines: readonly string[]): string {
  let text = "";
  for (const raw of lines) {
    const line = raw.trim();
    const stop = !line || HEADING.test(line) || SKIP.test(line);
    if (text && (stop || LIST_MARK.test(line))) break;
    if (!stop) text = `${text} ${plain(line)}`.trim();
  }
  return text;
}

/** The first sentence under "Summary", or the first sentence of a text without that heading. */
export function firstSentence(work: string | null | undefined): string | null {
  const lines = (work ?? "").split(/\r?\n/);
  const at = lines.findIndex((l) => SUMMARY_HEADING.test(l.trim()));
  const after = at < 0 ? [] : lines.slice(at + 1);
  const end = after.findIndex((l) => HEADING.test(l.trim()));
  const text = firstText(end < 0 ? after : after.slice(0, end)) || firstText(lines);
  let sentence = "";
  for (const { segment } of new Intl.Segmenter("en", { granularity: "sentence" }).segment(text)) {
    sentence += segment;
    if (!SHORT_FORM.test(sentence)) break;
  }
  return sentence.trim() || null;
}

/** At most `max` characters, cut after a whole word. A text that already ends in "…" was cut
 *  somewhere, perhaps inside a word, so its last word goes too. */
export function shorten(text: string, max: number): string {
  const whole = text.trim();
  const cut = /(?:…|\.{3})$/.test(whole);
  const body = whole.replace(/\s*(?:…|\.{3})$/, "");
  if (!cut && whole.length <= max) return whole;
  const room = body.slice(0, max - 1);
  const midWord = cut || /\S/.test(body.charAt(max - 1));
  const words = midWord && /\s/.test(room) ? room.replace(/\s+\S*$/, "") : room;
  return `${words.replace(/[\s,;:]+$/, "")}…`;
}
