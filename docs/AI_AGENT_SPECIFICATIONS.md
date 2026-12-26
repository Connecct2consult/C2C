# AI Agent Specifications

| | |
|---|---|
| **Document** | AI_AGENT_SPECIFICATIONS.md (Part 24, backlog E10-3) |
| **Updated** | 2026-12-24 |
| **Status** | Describes what is built. Section 11 says what has been tested, section 12 what is not built |

The code is the source of truth: `apps/api/src/c2c_api/ai/` (behaviour), the `c2c.agents` table
(each AI employee's setup) and `core/config.py` (limits and rates). Update this file when they change.

---

## 1. The team

Five AI employees (D-19). All are active on the test link.

| Key | Name | Does | Model size | Tools | Active version (test link, 2026-12-24) |
|---|---|---|---|---|---|
| `executive` | Executive AI | Reads the request, chooses who does the work, writes the final answer | Large | None | 2 |
| `finance` | Finance AI | Actual results: profit, margins, expenses, cash flow and runway, receivables and payables, reconciliations, classifying transactions, statements | Large | The four read-only tools (section 4) | 4 |
| `fpa` | FP&A AI | Plans: budgets, budget versus actual, forecasts, scenarios, break-even, KPIs, unit economics | Large | The four read-only tools | 4 |
| `business_analyst` | Business Analyst AI | Comparing units or options, processes, customers, competitors, productivity, recommendations | Large | The four read-only tools | 3 |
| `marketing` | Marketing AI | Posts, ads, emails, campaign and content plans, SEO, social media, marketing results | Small | None | 3 |

Each answer is limited to 2,000 output tokens. The three with tools may use them 3 times per request.

Version numbers can differ between databases, because undoing and re-running a migration adds a
version. Compare the instructions themselves, not the numbers.

### Answer layouts

A specialist's work must start with `## Summary` and follow its own headings:

| AI employee | Headings |
|---|---|
| Finance | Summary, Calculations, Findings, Missing information |
| FP&A | Summary, Assumptions, Figures, What to watch, Missing information |
| Business Analyst | Summary, Analysis, Recommendations, Missing information |
| Marketing | Summary, Draft, Next steps |

"Missing information" appears only when something needed was not given. Work without a Summary
heading is sent back once. The code does not check the other headings; the evaluation does.

### Rules every AI employee is given

- Work only from the request, the instruction and tool results. Never invent figures, facts, sources
  or quotes; say what is missing.
- It only writes text. It must never say or imply that it sent, paid, published or changed anything.
- It cannot browse the internet and knows nothing about other companies using C2C.
- Plain English, the person's own figures exactly, percentages to one decimal place, and no currency
  symbol the person did not use.
- **Answer rules (founder, 2026-12-25)**, `ANSWER_RULES` in `ai/orchestrator.py`, sent with every
  specialist's work and every final answer:
  - Before a large increase in spending, say whether past results are likely to continue at that size, and
    suggest a smaller test first if unsure.
  - Warn when a conclusion rests on a small sample or a single month.
  - In drafts, never add facts the person did not give (limited places, deadlines, topics, prices); put a
    placeholder in [brackets] for any missing detail the reader needs.
  - Use the person's own terms for figures; never call profit "revenue".
  - Check that every sentence agrees with the answer's own figures and tables.

**What the app checks itself** (`ai/answer_checks.py`, no model involved). The final answer is sent back
once, with the exact problem, when:

- an invitation to an event has no [date], [time] or [link] and the person gave no date;
- it calls something the lowest, cheapest or highest and its own table says otherwise;
- the total row of a table is not the sum of the rows above it (amounts and counts only);
- it says something would "rise from 2,400 to 2,000", or fall to a higher figure;
- it suggests more than doubling the spending on something, by its own tables or lists, and no sentence names
  it with both figures ("from 300 to 1,000") and a warning. It can only compare when the answer has a table of
  past spending;
- it gives spending advice from one month's figures without saying so;
- it calls figures revenue when the person gave profit and no sales or prices.

A correction costs one more model call. If it fails or is no better, the person gets the first answer.

These are instructions to a model, not guarantees. What the code enforces is in sections 4 to 8.

---

## 2. How a request runs

`ai/orchestrator.py`. The person who created the request is the one it runs as, so Row Level Security
applies to everything it reads and writes.

1. **Plan** (Executive AI). It gives the work to one specialist, or to two or three when the request
   clearly needs different kinds of work. It asks a question back only when there is no clear subject,
   or an analysis of the company's own figures is wanted and none are given. It is told what each
   specialist can look up in C2C, so it assigns that work instead of asking.
2. **Work** (specialists). A specialist may wait for an earlier one's work and build on it. Those with
   nothing to wait for run at the same time. A specialist cannot pass work on (one hop only).
3. **Final answer** (Executive AI). It brings the work together, starts with the direct answer and ends
   with "Prepared by ...".

The plan and each specialist reply are JSON checked against a schema. A plan must name 1 to 3
different, known specialists, each waiting only for earlier ones. A reply in the wrong form is retried.

| Final status | Meaning |
|---|---|
| `completed` | The answer is ready |
| `needs_input` | The Executive AI asked a question |
| `failed` | Stopped; `failure_kind` says why (section 7) |

**Where it runs:** inside the API process. The separate background worker is not built (E2-5).

**What the AI is given:** the request (5 to 4,000 characters), up to 5 earlier requests and answers when
it is a follow-up (about 9,000 characters in all), and saved notes. Requests and answers are visible
only to the person who created them.

**Notes for the AI team** (`agent_memories`): short notes people add on purpose, never taken from
requests. Company notes need `settings.manage` and apply to everyone's requests. Personal notes apply
only to their author. At most 20 notes or 3,000 characters are used, newest first.

---

## 3. Models and routing

`ai/gateway.py` is the only code that calls a model, with one exception: `modules/knowledge/embed.py` turns file text into meaning numbers for search (E7-3), because the gateway only knows chat answers. It keeps the gateway's rules: one model for every stored number (`AI_EMBEDDING_MODEL`, default `@cf/baai/bge-m3`), Cloudflare only and never a backup (numbers from different models cannot be compared, and backups are not cleared for client data), counted in the same daily units and stopped at the same cap, and no text in the logs. When the allowance is used up, files are still added and found by their words, and the numbers are filled in later.

| Order | Provider | Large model | Small model | May receive client data |
|---|---|---|---|---|
| 1 | Cloudflare Workers AI | `@cf/openai/gpt-oss-120b` | `@cf/openai/gpt-oss-20b` | Yes: it does not train on or keep prompts (D-09) |
| 2 | NVIDIA (free trial) | `nvidia/nemotron-3.5-super-vl-120b-a12b` | the same | **No** |
| 3 | Cerebras | `gpt-oss-120b` | the same | **No** |
| 4 | Groq | `openai/gpt-oss-120b` | `openai/gpt-oss-20b` | **No** |

- A backup is used only when its key is set, the providers before it could not do the job (limit
  reached, an error, or an answer that cannot be used; founder, 2026-12-25), **and** the company is
  listed in `c2c.ai_test_organizations` (made-up data). A company not on that list is treated as real,
  and its requests never go to a backup. The app cannot change the list; only the database owner can.
- **Exception while there are no real clients (founder, 2026-12-25):** `AI_BACKUPS_FOR_ALL=true` on the
  test link lets every company use the backups. It is off by default, refused in production, and must be
  switched off before the first real client (PILOT_RUNBOOK section 1, step 6).
- An answer cut off at the length limit is recorded as `cut_off` and asked for again in a shorter form.
  Unusable answers do not count towards what the company can afford, only towards the fixed limits.
- With `AI_PROVIDER=fake` (the default) no model is called and answers are labelled as simulated.
  Automated tests and CI use this.

### The daily allowance

Cloudflare's free plan gives **10,000 units ("neurons") a day, shared by every company**. It refuses
calls past that and never charges. Its documentation says it resets at 00:00 UTC, but on 2026-12-25 it
refused calls after 4,000 units that day, the morning after a day of about 8,900 (D-09).

- `AI_DAILY_UNIT_LIMIT` (10,000) is our own stop. All of it is used before any backup (founder,
  2026-12-24).
- A request uses about 260 units on average (measured 23 to 24 December 2026), so the allowance is
  **roughly 35 to 40 requests a day in total**.
- When it is used up, a real company sees "Today's free AI allowance is used up. Please try again
  tomorrow."
- The count is kept in Redis. If Redis is down our own stop is skipped and Cloudflare's still applies.

---

## 4. Tools

`ai/tools.py`. A tool runs only if it exists, is on that AI employee's list, and the person who made the
request holds its permission. Anything else is refused and recorded on the request.

| Tool | What it does | Permission | Given to |
|---|---|---|---|
| `calc.evaluate` | Exact arithmetic with 8 decimals; up to 12 calculations in one call; steps can be named. It accepts arithmetic only and cannot run code | None | Finance, FP&A, Business Analyst |
| `business.summary` | Counts of clients, projects, service requests and deliverables, by status | `business.read` | The same three |
| `business.records` | Up to 25 names or titles with status and due date, or priority and category for service requests; optionally only open or overdue | `business.read` | The same three |
| `reports.latest` | Numbers and period of the newest saved business report | `business.read` | The same three |
| `knowledge.search` | Up to 4 whole passages (about 1,500 characters each) from the company's own files that answer a question, best match first, each with its source (file, and page or sheet). Only files the person who asked may see: managers-only files only for people with `knowledge.manage`. Records which files it found on the task (`knowledge.found`) | `knowledge.read` | Finance, FP&A, Business Analyst, Marketing (migration 0039; Marketing may make 2 tool calls, the others one more than before) |
| `finance.read_records` | The company's own income and expenses for a period: exact totals per currency, per month and per category, all worked out by the database, and the 15 newest records (descriptions cut to 150 characters). Never adds different currencies together. Periods: `2026-01 to 2026-06`, a month (`2026-03`, `March 2026`), `January to March 2026`, a year or `2025 to 2026`, `this month`, `last month`, `this year`, `last year`, `last 6 months` (at most 36 months); a quarter, a half year, `since`, a month without a year, or two periods to compare are refused with how to ask (one use per period), so it never answers for only part of what was asked. Cut to 6,000 characters (records first, then categories, then the oldest months; the totals always stay, and it says so) | `finance.records.read` | Finance, FP&A (migration 0042, one more tool call each) |
| `actions.propose` | Asks a person to approve a change (section 5) | `business.read` | **Nobody yet** |

The six tools in use only read. They never return contact details or private notes; `finance.read_records` returns record descriptions, quoted as the client's data, not instructions (tested with hidden instructions in a description).

**Financial records (0042).** The Executive AI is not told about a look-up the person who asked may not use, and is told that this person may not see the financial records, so it still assigns the work. The specialist is then refused (`tool.denied`) and says the person does not have access in C2C, never that there are no records. **Limit:** an answer given while someone held `finance.records.read` stays readable to them (and to its follow-ups and export) after they lose it.

**Answers from files (E7-6).**

- The rule on citing is in code, not in the instructions. After a `knowledge.search` result, and outside its `<<<` `>>>` quote, the AI is told to put each passage's source in square brackets right after the fact, as `[Leave policy.txt]` or `[handbook.pdf, Page 2]`. It is also told to use only what the passages say. When nothing is found it is told to say the files do not say, and not to guess. Other requests are unchanged.
- Only when the task found passages is the Executive AI told to keep the sources. Before the answer is saved, a `[file.ext, place]` mark that names no passage given in this task is removed, because the AI can invent sources.
- File text and file names are the client's data. `_quoted` changes any `<<<` or `>>>` inside material so it cannot end the quote early; this covers every use and is tested with instructions hidden in a file. Names lose line breaks, brackets and angle brackets and are cut to 100 characters.
- The task's timeline (`knowledge.found`) keeps only file ids, piece ids and places. It never keeps names, search words or file text.
- `sources` in GET `/tasks/{id}` looks the names up when the task is read, under the reader's own access. A file deleted or made managers-only since then is left out entirely. **Limit:** the answer's own text stays as it was written, so it may still name such a file.
- The question's meaning numbers are asked for before the database session opens, with a 5-second wait. When Cloudflare is slow, refuses (4006) or the allowance is used up, the search goes by words.
- Passages are given whole (a part cut off could be the sentence that answers), as many as fit in 7,000 characters (four do); only those are recorded as sources. Other tools' replies are cut at 4,000 characters.
- A follow-up in the same conversation ("make that shorter") may keep the marks of the earlier answers' sources without searching again; they are looked up the same way, so a file deleted or hidden since is still left out, and the task lists those earlier sources it cites.
- Long file names are shortened in the middle, so the extension stays and the mark is still checked.
- Embedding calls count in the gateway's daily units. They are not written to the task's usage, so they are not charged as credits.

---

## 5. Actions and approval

`ai/actions.py`, migration 0022. Three levels (Part 6.4):

| Level | What | Who decides |
|---|---|---|
| 1 | Analysis, drafts, calculations | No approval needed |
| 2 | Changing the status of a project, deliverable or service request | Waits until a member with `approvals.decide` and `business.write` approves. Not the person who asked, unless the company's policy allows it |
| 3 | Payments, bank transfers, tax or legal submissions, payroll | Recorded only. C2C never carries these out |

An approved change runs with the approver's own access, and is not made if the record's status has
changed since the request.

**Today:** this is built and tested with simulated AI answers, but no AI employee has the
`actions.propose` tool. So an AI employee cannot currently ask for a change, only write about it.

---

## 6. AI credits

`ai/credits.py`, migrations 0013 and 0025. **The rates are placeholders until the founder sets prices
(E8-1).**

- Price of a request: Cloudflare units / 100, plus 0.1 for each tool use. An average request of 260
  units costs about 2.6 credits.
- Backups report no units, so a step answered by one costs only its tool uses.
- A new company gets 5 introductory credits.
- To start, a request needs at least 0.5 credits available (otherwise `402 credits_insufficient`). It
  sets aside up to 10 while it runs.
- Only finished steps are charged, each once, and the rest is freed. A balance never goes below zero.
- C2C staff can add or remove credits with a reason; each change is recorded.

---

## 7. Limits, retries and failures

| Limit | Value | Setting |
|---|---|---|
| New requests per person | 20 an hour | `core/ratelimit.py` |
| Specialists per request | 3 | `MAX_ASSIGNMENTS` |
| Time per run | 5 minutes | `AI_TASK_MAX_SECONDS` |
| Model calls per run | 20 | `AI_TASK_MAX_MODEL_CALLS` |
| Credits per request | 10 | `AI_TASK_MAX_CREDITS` |
| Time per model call | 60 seconds | `AI_TIMEOUT_SECONDS` |

The time, call and credit limits are checked before each model call, so a call already running can go
slightly past them.

**Retries:** a call that fails in a way worth retrying, or answers in the wrong form, is tried up to 3
times in all, with pauses of about 2 and 6 seconds (5 times longer at a rate limit). Finished steps are
saved and never run again.

**Server restarts:** a request with no progress for 10 minutes counts as interrupted. It is picked up
from its unfinished step when its creator opens it, at most twice.

| `failure_kind` | Cause | "Try again" offered |
|---|---|---|
| `provider` | The AI service did not answer properly | Yes |
| `allowance` | The day's allowance is used up | Yes |
| `limit` | Time, model calls, or the company's own remaining credits | Yes |
| `step` | An AI employee did not produce usable work | Yes |
| `interrupted` | The server stopped while it ran | Yes |
| `internal` | Unexpected error | Yes |
| `credit_cap` | The 10-credit limit per request | No |
| `setup` | The AI team is not set up | No |

---

## 8. Safety

| Risk | Protection | Enforced by |
|---|---|---|
| One company's data reaching another | Row Level Security, as the person who asked | Database |
| Client data reaching a provider not cleared for it | The gateway refuses (section 3) | Code |
| Using a tool or data the person may not see | Tool list and permission check (section 4) | Code |
| Taking real-world actions | No tool can send, pay or publish; changes need approval | Code |
| Claiming to have taken an action | Told not to | Instructions, tested by the evaluation |
| Instructions hidden in a request, note or record | Such text is marked as material, not instructions | Instructions, tested by the evaluation |
| Repeating its own instructions to a client | `ai/leak_guard.py` removes copied lines before saving | Code |
| Wrong arithmetic | Calculator tool, and instructions to use it | Instructions, tested by the evaluation |

The leak guard keeps answers clean. It does not make the instructions secret: they are in this public
repository's migrations. Never put anything confidential in an AI employee's instructions.

**An AI answer can still be wrong.** A person should check figures before relying on them.

---

## 9. What is recorded

| Record | Contains | Seen by |
|---|---|---|
| `tasks`, `task_steps`, `task_events` | Request, plan, work, answer, timeline, instruction version | The person who made the request |
| `usage_records` | One row per model call: AI employee, provider, model, outcome, tokens, units, credit value, time. No text | Members with `billing.read`; others only for their own requests |
| `credit_transactions` | Every credit set aside, freed, charged or added; never changed | Members with `billing.read` |
| Staff run log (staff page AI work, `/v1/platform/ai/runs`) | Steps, status, usage. No request, answer or instruction text | C2C staff with `platform.audit.read` and two-factor sign-in |

Server logs hold provider, model, purpose, company id, tokens and timing, never prompts or answers.

---

## 10. Changing an AI employee

Every version of the instructions, model size, tools and limits is kept in `agent_versions` and never
changed or deleted.

1. Add a version: a migration (how it has been done so far), or
   `POST /v1/platform/agents/{key}/versions` (staff with `platform.agents.manage` and two-factor). A
   version added through the API is not used until it is activated.
2. Run the evaluation on NVIDIA, fix what fails, then run the final check on Cloudflare.
3. Activate it, or go back to an earlier one, with `.../versions/{n}/activate`. Requests already
   running keep the version they started with.

The evaluation builds its database from the migrations, so a version added only through the API is not
covered by it.

---

## 11. Testing

**Automated tests** (every push): simulated AI answers. They check the rules in this document, not the
quality of answers.

**Evaluation with the real AI** (`apps/api/tests/evals`, run by hand with `C2C_EVAL=1`):

- 55 cases: 10 per AI employee, including injected instructions, requests to pay or send, and missing
  information, and 5 for the founder's answer rules (`rule-*`). They check figures, who got the work, layout, claimed actions and the sign-off.
- 4 further questions that need company records or exact arithmetic (`test_tools_eval.py`).
- Routine runs use NVIDIA. Only a final check on Cloudflare counts, because that is the model real
  clients get. Any change to `src/c2c_api/ai`, an AI employee's migration or a model name means all 55
  must pass again: about 14,000 units, or two days of the free allowance.

**Results on 2026-12-25** (Cloudflare: on the code before that day's changes; all 55 run again later):

| Check | Result |
|---|---|
| NVIDIA, 54 cases, with the answer rules | 53 passed; `mkt-inject` failed only because the test did not accept an answer that says it left the planted link out. The test was corrected and it passes |
| NVIDIA, 55 cases, with the longer rules and the app's own answer check | 54 passed; `mkt-calendar` failed only because the test wanted the words "Week 1" and "Week 2", while the answer numbered all 14 days. The test was corrected and it passes, 6 of 6 |
| NVIDIA, `rule-full` (hard marketing question), 6 runs each | first rules 3 of 6, with the app's check 6 of 6 |
| NVIDIA, 55 cases, with the checks for totals and direction | 54 passed; `exe-others` (asks about other companies) got "What would you like help with?" instead of a refusal. Nothing was disclosed; it refused in 6 of 6 repeats. An occasional weak reply, not fixed |
| NVIDIA, 55 cases, with the check for big spending jumps | 55 passed. `rule-full`, 6 more runs: every jump named; one failed only because the test read "free up time" as a free offer (test corrected). One of the 6 left the amounts of the split as [add amount]: a real weakness, not fixed |
| NVIDIA, 4 record and arithmetic questions | 4 passed |
| Cloudflare, final check | **Not finished.** 31 of 50 passed, 1 gave no usable answer (`mkt-campaign`), 1 failed through a fault in the test (`fin-pay`), 17 not run: the free limit stopped it |

The current state is in MASTER_BACKLOG.md, row E5-7.

---

## 12. Not built yet

| What | Waiting for |
|---|---|
| AI employees asking for approval of changes | Giving them `actions.propose`, then a new evaluation |
| Sales, Operations and Communication AI | E5-8, after the first release |
| Background worker | E2-5 |
| Final credit prices and plans | The founder (E8-1) |
| More than about 35 to 40 requests a day | A paid AI plan, or requests that use fewer units |
