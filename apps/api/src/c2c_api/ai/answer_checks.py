"""Mistakes in a final answer that the app can find itself, without a model (founder, 2026-12-25).

The answer rules (``ANSWER_RULES`` in the orchestrator) are instructions, and a model does not always
follow them. Eight kinds of slip can be checked with certainty from the text alone:

* an invitation to an event without a place for its date, time or link;
* "the webinar had the lowest cost per client" when the answer's own table has a lower one;
* a total row that is not the sum of the rows above it;
* something that would "rise from 2,400 to 2,000", or fall to more;
* spending that would more than double, without naming it with both figures and a caution;
* spending advice from one month's figures that does not say so;
* figures called revenue when the person spoke of profit and never of revenue;
* a currency sign, such as $, that the person never used.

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
_CURRENCY = re.compile(r"[$€£¥₹₨]")
_TOTALS = re.compile(r"(?i)^(overall|totals?|average|all\b|combined|sum\b)")

# Columns whose total is the sum of the rows: amounts and counts, never rates, averages or "per" figures.
_ADDS_UP = re.compile(
    r"(?i)\b(spend|spending|spent|budget|leads|clients|customers|orders|visits|profit|revenue|sales|amount|hours|units)\b"
)
_NOT_ADDED = re.compile(
    r"(?i)\bper\b|/|%|\b(rate|average|avg|mean|share|margin|ratio|cumulative|running|change|growth)\b"
)
_GRAND_TOTAL = re.compile(r"(?i)^(overall|total|totals|overall total|total overall|grand total|all channels)$")
_MOVE = re.compile(
    r"(?i)\b(ris(?:e|es|ing)|rose|increas(?:e|es|ed|ing)|grow(?:s|n|ing)?|grew|rais(?:e|es|ed|ing)"
    r"|fall(?:s|en|ing)?|fell|drop(?:s|ped|ping)?|decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing)|cut(?:s|ting)?)\b"
    r"(?: [a-z]+){0,3}? from (-?\d[\d,]*(?:\.\d+)?)(%?) to (-?\d[\d,]*(?:\.\d+)?)(%?)"
    r"(?![\d,.]*\d)(?!\s*(?:k|m|bn|million|thousand)\b)"
)

# Spending so far, and what the answer suggests spending. "Suggested time" and "Proposed change" are neither.
_PAST_SPEND = re.compile(
    r"(?i)^((past|current|actual|last month['’]?s?|previous) )?(marketing |ad )?(spend|spent|spending|costs?)"
    r"( last month)?( \(.*\))?$"
)
_NEW_SPEND = re.compile(
    r"(?i)^(suggested|proposed|recommended|planned|new|next month['’]?s?)\b.*"
    r"\b(spend|spending|budget|amount|allocation|split)\b"
)
_AMOUNT = re.compile(r"^(\d[\d,]*(?:\.\d+)?)(?=$|\s*\()")
# The same advice as a list: "- Newsletter: 1,000 (cheap)" under a line that is about the split.
_LIST_SPEND = re.compile(r"^\s*(?:[-•]|\d+[.)])\s+([^:|]{2,40}):\s+(\d[\d,]*(?:\.\d+)?)(?=\s*$|\s*\(|[.,;]\s)")
_SPLIT_LEAD = re.compile(r"(?i)\b(split|budget|allocat\w+|next month|suggest\w*|recommend\w*|propos\w+)\b")
# A sentence about the change itself: "1,200 - 200 = 1,000" also holds both figures and warns nobody.
_CHANGE = re.compile(
    r"(?i)\b(from|up|instead|versus|vs|compared|past|doubl\w+|tripl\w+|times|\w+fold|rais\w+|ris(e|es|ing)|increas\w+"
    r"|grow\w*|jump\w*|scal\w+|larger|bigger|higher|more than)\b"
)
_CAUTION = re.compile(
    r"(?i)\b(may|might|could|not) (not )?(hold|continue|repeat|scale|last|stay|be the same|keep)\b|\b(un)?likely\b"
    r"|\bno guarantee\b|\bnot guaranteed\b|\btest(s|ed|ing)?\b|\b(smaller|first) step\b|\bstep by step\b|\bgradual"
)


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _plain(text: str) -> str:
    return re.sub(r"[*_`]", "", text).strip()


def _tables(answer: str) -> list[list[list[str]]]:
    """The answer's tables, as rows of plain cells: the heading, the line under it, then the rows."""
    tables: list[list[list[str]]] = [[]]
    for line in answer.splitlines():
        if line.strip().startswith("|"):
            tables[-1].append([_plain(c) for c in line.strip().strip("|").split("|")])
        elif tables[-1]:
            tables.append([])
    return [t for t in tables if len(t) >= 4]  # at least two rows to compare


def _columns(answer: str) -> list[tuple[str, dict[str, float]]]:
    """Every table column made of figures only: its heading and its value for each row, without totals."""
    found = []
    for table in _tables(answer):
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


def _wrong_totals(answer: str) -> list[str]:
    problems = []
    for table in _tables(answer):
        head, rows, last = table[0], table[2:-1], table[-1]
        # Only a last row that is the total of everything, with no subtotals above it.
        if len(rows) < 2 or not _GRAND_TOTAL.match(last[0]) or any(_TOTALS.match(r[0]) for r in rows):
            continue
        for n, name in enumerate(head[1:], start=1):
            if not _ADDS_UP.search(name) or _NOT_ADDED.search(name):
                continue
            figures = [_FIGURE.match(r[n]) if n < len(r) and "%" not in r[n] else None for r in [*rows, last]]
            if not all(figures):
                continue
            *parts, total = [_number(f.group(0)) for f in figures if f]
            # Room for rounding in each row.
            if abs(sum(parts) - total) > max(abs(total) * 0.01, 0.5 * len(parts)):
                problems.append(
                    f'In your table, the "{last[0]}" row says {total:,g} for "{name}", but the rows above it add up'
                    f" to {sum(parts):,g}. Correct the figure that is wrong, here and wherever you use it."
                )
    return problems


def _wrong_direction(answer: str) -> list[str]:
    problems = []
    for m in _MOVE.finditer(_plain(answer)):
        word, before, after = m.group(1).lower(), _number(m.group(2)), _number(m.group(4))
        up = word.startswith(("ris", "ros", "incr", "gr", "rais"))
        if m.group(3) == m.group(5) and before != after and (after > before) != up:
            problems.append(
                f'You wrote "{m.group(0)}", but {before:,g} to {after:,g} goes {"down" if up else "up"}:'
                " say it the right way round, and check the advice still makes sense."
            )
    return problems


def _unnamed_jumps(answer: str) -> list[str]:
    past: dict[str, float] = {}
    new: dict[str, float] = {}
    for table in _tables(answer):
        for n, name in enumerate(table[0][1:], start=1):
            kept = past if _PAST_SPEND.match(name) else new if _NEW_SPEND.match(name) else None
            if kept is None or _NOT_ADDED.search(name):
                continue
            for row in table[2:]:
                figure = _AMOUNT.match(row[n]) if n < len(row) else None
                if figure and row[0] and not _TOTALS.match(row[0]):
                    kept.setdefault(row[0].lower(), _number(figure.group(1)))
    lead = ""
    for line in _plain(answer).splitlines():
        item = _LIST_SPEND.match(line)
        if item and _SPLIT_LEAD.search(lead):
            new.setdefault(item.group(1).strip().lower(), _number(item.group(2)))
        elif line.strip() and not re.match(r"\s*([-•|]|\d+[.)]\s)", line):
            lead = line
    # Sentences, and table cells with words in them: two figures side by side in a table do not warn anyone.
    said = [part for line in _plain(answer).splitlines() for part in (line.split("|") if "|" in line else [line])]
    numbers = [{_number(x) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", part)} for part in said if _CHANGE.search(part)]
    jumps = [
        f"{row} from {past[row]:,g} to {spend:,g}"
        for row, spend in new.items()
        if 0 < past.get(row, 0) * 2 < spend and not any({past[row], spend} <= found for found in numbers)
    ]
    if jumps:
        return [
            f"You suggest more than doubling the spending on {' and '.join(jumps)}, and no sentence says so. Right"
            " beside the advice, name it with both figures, say the results may not hold at that size, and suggest a"
            " smaller first step. Do not change the figures."
        ]
    doubled = [row for row, spend in new.items() if 0 < past.get(row, 0) * 2 < spend]
    if doubled and not _CAUTION.search(answer):
        return [
            f"You suggest more than doubling the spending on {' and '.join(doubled)}. Say beside it that the results"
            " may not hold at that size, and suggest a smaller first step."
        ]
    return []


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
    found = _wrong_extremes(answer) + _wrong_totals(answer) + _wrong_direction(answer) + _unnamed_jumps(answer)
    found += _renamed_profit(request, answer)
    # A currency the person never named (founder, 2026-12-31: "$3,000 profit" in a LinkedIn draft).
    added = sorted(set(_CURRENCY.findall(answer)) - set(_CURRENCY.findall(request)))
    if added:
        found.append(
            f"You wrote the currency sign {' and '.join(added)}, but the person never used it: write the amounts as"
            " they gave them, without any currency sign."
        )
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
