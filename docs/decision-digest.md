# The decision digest (user preference, recorded 2026-09-29)

Extracted verbatim from the pre-compaction [`AGENTS.md`](../AGENTS.md) on 2026-09-30 (lines 63-100 of [`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md)), as the on-demand
home for detail the compact contract links to. The only edit is the publishing path, which
moved the same day (`local_sql_fixes/cpp/` -> `framework/`); everything else — every date,
measurement and trap — is the original text. Exact pre-move bytes:
[`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md).

---

## Asking the user to decide (the decision-digest format)

**Every open choice that needs the user's call is presented as a batched question digest, never as
prose buried in a report** — the user asked for this by name (2026-09-29: *"I really like the decision
digest presentation like this; record this as a preference for this project - all choices/questions
requiring my decisions should be presented this way. This helps prevent necessary decisions from being
lost."*). A finished piece of work therefore ends with the work's evidence **and** the next decisions.

The shape:

* **4 questions per round, looping.** Answer a round, the next four arrive; the user can stop at any
  point (and say so), and can also answer in prose.
* Each question carries a **short chip header naming the item** (e.g. `218 · wipe policy`), one
  sentence of context with the measured evidence, and **2-5 concrete options** whose descriptions
  carry the tradeoff, the cost and the reference. **Mark the recommended option.**
* The UI's *Other (type your own)* is the escape hatch — the user often replaces an option list with
  their own design. **Record a typed answer verbatim**, and when it opens a design question (as
  "turn Voidspark's tank ladders into a `VoidSparkStrategy`" did) scope it with follow-up questions in
  the next round instead of guessing at the implementation.
* **Record every answer immediately and verbatim** in a durable place — the running ledger during the
  session, then the roadmap master (`$RUNTIME_ROOT/roadmap/items.sqlite`, outside git, tool-only, via `roadmap add`/`record`/`done`) and the matching
  `docs/history/` narrative when the round closes. Stopping mid-loop must never lose what was already
  chosen; a deferred item stays in the digest with its reason attached.
* Ask **after** the current work item is finished (or when it is genuinely blocked on the answer), not
  mid-implementation, and never ask for anything the repo, the config or the tools can answer.

The first use of the format is item 220's round: ledger `local://lfg220-decisions.md`, answers folded
into the roadmap master when the round closes.

**Always ask for clarifications (user preference, recorded 2026-10-08).** The user asked by name
(2026-10-08: *"always ask me for clarifications (note that as my preference)"*): when a task is
ambiguous, when an assumption would have to be made, or when more than one reasonable reading exists,
**pose the question in the digest before acting** (delivered through AskUserQuestion —
see below) rather than choosing silently and proceeding. A
guessed decision that later needs reversing costs more than the question would have. This is broader
than the end-of-work digest: it applies *during* a task, at the moment the ambiguity appears.

**The digest is the channel, not a ceremony.** Every choice that needs the user's call is posed in
the AskUserQuestion question UI (chip header, 2-4 options with the tradeoff and the
recommendation marked) at the moment it arises or when the current work item closes — a choice written
as a prose option list inside a report is a bug, and so is answering a counter-question in prose and
leaving the choice open there. 2026-09-29: two
answers were taken properly (D1, D2), but after the user's counter-question D2 sat in prose through
several turns as "Open for your call: …" instead of being re-posed, which is exactly the loss the format
exists to prevent. A deferred choice stays in the *next* round with its reason attached, and the ledger
tracks each as presented / answered / deferred so no choice is ever restated as if still open.

## Delivering the digest: AskUserQuestion (2026-10-08; Claude Code since 2026-10-09)

The digest is delivered **interactively** by Claude Code's built-in AskUserQuestion tool (under pi it
was `ask_user_question` from `npm:@juicesharp/rpiv-ask-user-question`, the same schema). It renders a
terminal questionnaire; the model sends up to four questions per call.
The schema is the digest one-to-one:

| digest element | tool field |
|---|---|
| the round (the "4 per round") | `questions[]`, **max 4 per call** — one call is one round |
| chip header naming the item (`218 wipe`) | `header` (≤ 12 chars) |
| the question text | `question` |
| 2-5 options, each with its tradeoff | `options[]` (2-4), each an option `label` (1-5 words, ≤ 60 chars) + `description` |
| the recommended option | make it the **first** option and append `(Recommended)` to its label |
| *Other (type your own)* | the runtime-appended *Other* row — **never author it** |
| multiple checkbox | `multiSelect: true` |
| richer context (mockup, diff, config) | `options[].preview` (markdown, single-select only) |

Rules that still bind: **record every answer verbatim immediately**; a deferred choice stays in the
next round with its reason attached; **do not stack back-to-back calls** — group the round into one
invocation, and loop only when it exceeds four questions. The answers come back as structured data
(each question's selected labels, plus any notes), so a round survives compaction in the transcript. When the host has no UI (non-interactive run), the tool is absent and the digest falls
back to the batched text form this file describes.


## The live-verification plan question (item 611, 2026-10-16)

Every grilling that ends in `dispatch ready` carries one more question: the item's **whole live-verification
plan** (user 2026-10-16: "Full plan asked"). The drafted plan - each step, its command, its expected output - goes
in the `preview` of the options; the options are the verdicts: `auto` (an agent verifies alone: status, observe
db/console/logs, startcheck, `.wth`) and `human` (needs the user in a client), recommended first, with *Other* for a
corrected plan. The confirmed plan is saved with `roadmap vplan set N --verdict auto|human --file F` and the answer
recorded verbatim like any other (`docs/roadmap-format.md`, `item_verify_plans`).
