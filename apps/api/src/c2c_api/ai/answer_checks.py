"""Mistakes in a final answer that the app can find itself, without a model (founder, 2026-12-25).

The answer rules (``ANSWER_RULES`` in the orchestrator) are instructions, and a model does not always
follow them. Four kinds of slip can be checked with certainty from the text alone:

* an invitation to an event without a place for its date, time or link;
* "the webinar had the lowest cost per client" when the answer's own table has a lower one;
* spending advice from one month's figures that does not say so;
* figures called revenue when the person spoke of profit and never of revenue.

An answer with one is sent back once, with the exact problem. Nothing here changes an answer.
"""

import re

_EVENT = re.compile(
    r"(?is)\binvit\w*\b.{0,80}\b(webinar|workshop|seminar|event|open day|open evening|conference|training|meet-?up)\b"
)
_WHEN = re.compile(
    r"(?i)\b(mon|tues|wednes|thurs|fri|satur|sun)day\b|\btomorrow\b|\btonight\b|\b\d{1,2}(:\d{2}|\s?(am|pm))\b"
    r"|\b\d{1,2}(st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
    r"|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}\b|\b\d{1,2}/\d{1,2}\b"
)
_CLAIM = re.compile(
    r"(?i)(?<!second )(?<!second-)(?<!next )(?<!next-)\b(lowest|cheapest|highest)\s+([a-z][a-z -]{2,40})"
    r"(?:\s*[(:]?\s*(-?\d[\d,]*(?:\.\d+)?))?"
)
_FIGURE = re.compile(r"^-?\d[\d,]*(?:\.\d+)?(?=\s*(?:%|percent)?$)")
_GAVE_PROFIT = re.compile(r"(?i)\d\s+((gross|net)\s+)?profits?\b")
_GAVE_SALES = re.compile(r"(?i)\b(revenues?|sales|turnover|income|prices?|priced|sell|selling|sold|charges?|fees?)\b")
_ONE_MONTH = re.compile(r"(?i)\b(last|this|one) month\b")
_SPENDING = re.compile(
    r"(?is)\b(budget|split|spend|invest|put)\b.{0,60}\bnext (month|quarter|year)\b|\bshould (we|i)\b"
)
_SMALL_SAMPLE = re.compile(
    r"(?i)\b(one|single|1)[- ]month|\b(small|limited|tiny)\b[^.\n]{0,30}\b(sample|numbers?|data)\b"
    r"|\bonly (on )?(one|two|three|last|\d+)\b|last month['’]s \w+ only"
)
_TOTALS = re.compile(r"(?i)^(overall|totals?|average|all\b|combined|sum\b)")


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _plain(text: str) -> str:
    return re.sub(r"[*_`]", "", text).strip()


def _columns(answer: str) -> list[tuple[str, dict[str, float]]]:
    """Every table column made of figures only: its heading and its value for each row, without totals."""
    tables: list[list[list[str]]] = [[]]
    for line in answer.splitlines():
        if line.strip().startswith("|"):
            tables[-1].append([_plain(c) for c in line.strip().strip("|").split("|")])
        elif tables[-1]:
            tables.append([])
    found = []
    for table in tables:
        if len(table) < 4:  # heading, line and at least two rows to compare
            continue
        head, rows = table[0], [r for r in table[2:] if r[0] and not _TOTALS.match(r[0])]
        for n, name in enumerate(head[1:], start=1):
            figures = {r[0].lower(): _FIGURE.match(r[n]) if n < len(r) else None for r in rows}
            if len(figures) > 1 and all(figures.values()):
                found.append((name.lower(), {row: _number(f.group(0)) for row, f in figures.items() if f}))
    return found


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= max(abs(b) * 0.01, 0.05)


def _wrong_extremes(answer: str) -> list[str]:
    columns = _columns(answer)
    text = _plain(answer)
    problems = []
    for m in _CLAIM.finditer(text):
        word, what = m.group(1).lower(), m.group(2).strip().lower()
        # The longest heading the claim starts with: "cost per client at" is about "cost per client".
        named = [(n.split(" (")[0], v) for n, v in columns if re.match(rf"{re.escape(n.split(' (')[0])}\b", what)]
        if not named:
            continue
        name, values = max(named, key=lambda c: len(c[0]))
        best = max(values.values()) if word == "highest" else min(values.values())
        # Who the claim is about: the only row named in the same sentence, table row or list item before it.
        before = text[: m.start()].rsplit("\n", 1)[-1].lower()
        if not re.match(r"\s*([-|]|\d+\.)", before):
            before = re.split(r"[.!?;]\s", before)[-1]
        about = [row for row in values if re.search(rf"\b{re.escape(row)}\b", before)]
        wrong_row = len(about) == 1 and not _same(values[about[0]], best)
        wrong_figure = m.group(3) is not None and not _same(_number(m.group(3)), best)
        if wrong_row or wrong_figure:
            owner = " and ".join(row for row, v in values.items() if _same(v, best))
            who = f" about {about[0]}, whose {name} is {values[about[0]]:,g}" if wrong_row else ""
            line = (text[: m.start()].rsplit("\n", 1)[-1] + text[m.start() :].split("\n", 1)[0]).strip()[:300]
            problems.append(
                f'In the line "{line}", "{word} {name}"{who}: in your own table the {word} {name}'
                f" is {best:,g}, for {owner}."
                " Take the claim out or give it to the right one; do not change the figures."
            )
    return problems


def _renamed_profit(request: str, answer: str) -> list[str]:
    # Only when the person gave a profit figure and nothing that revenue could be worked out from.
    if not _GAVE_PROFIT.search(request) or _GAVE_SALES.search(request):
        return []
    lines = [x for x in answer.splitlines() if re.search(r"(?i)\brevenues?\b", x) and ("|" in x or re.search(r"\d", x))]
    if not lines:
        return []
    return ['You call figures "revenue", but the person gave profit: use their word, such as "profit before costs".']


def problems(request: str, answer: str) -> list[str]:
    """What is wrong with ``answer``, each as a sentence the model can act on (empty = nothing found)."""
    found = _wrong_extremes(answer) + _renamed_profit(request, answer)
    if _ONE_MONTH.search(request) and _SPENDING.search(request) and not _SMALL_SAMPLE.search(answer):
        found.append(
            "The spending advice rests on a single month, and the answer does not say so. Add one sentence right beside"
            " the advice that says it rests on one month and on how few clients or sales, with the numbers."
        )
    if _EVENT.search(request) and not _WHEN.search(request):
        placeholders = " ".join(re.findall(r"\[[^\]]*\]", answer)).lower()
        missing = [
            f"[{word}]"
            for word, also in (("date", "date"), ("time", "time"), ("link", "link|url|register|registration"))
            if not re.search(rf"\b({also})\b", placeholders)
        ]
        if missing:
            found.append(f"The invitation has no place for {', '.join(missing)}: put each in the draft itself.")
    return list(dict.fromkeys(found))
