# The decision digest

**Every open choice that needs the user's call is a batched question digest, asked through
AskUserQuestion, never prose buried in a report.** A finished piece of work ends with its evidence and
any open decisions.

## When to ask

* **At the moment of a real ambiguity** - a task that admits more than one reasonable reading, or an
  assumption that would have to be made - ask before acting: a guessed decision that later needs
  reversing costs more than the question. Batch every other choice into a digest at the end of the work.
* Never ask for anything the repo, the config or the tools can answer, and never re-ask the routine steps
  of an approved task.
* A choice written as a prose option list inside a report is a bug, and so is answering a counter-question
  in prose and leaving the choice open: re-pose the choice in the question UI.

## The shape

* **4 questions per round, looping**: one AskUserQuestion call is one round; answer a round and the next
  four arrive. Group the round into one call - no back-to-back calls. The user can stop at any point or
  answer in prose.
* The **question text names the item** (`item N`): the approval record (`tools/hooks/approval-record.ts`)
  reads only the question text. The `header` is a short tag of at most 12 characters (`wipe policy`).
* Each question carries one sentence of context with the measured evidence and **2-4 concrete options**
  whose descriptions carry the tradeoff, the cost and the reference.
* The UI's *Other (type your own)* is the escape hatch. When a typed answer opens a design question, scope
  it with follow-up questions in the next round instead of guessing at the implementation.
* **Record each decision immediately** - one line, the choice itself, not a transcript - in the roadmap
  master through `roadmap add`/`record`/`done`. A deferred choice stays in the next round with its reason
  attached.

| digest element | AskUserQuestion field |
|---|---|
| the round | `questions[]`, max 4 per call |
| the question, naming `item N` | `question` |
| the short tag | `header` (≤ 12 chars) |
| 2-4 options, each with its tradeoff | `options[]`, each a `label` (1-5 words, ≤ 60 chars) + `description` |
| the recommended option | the **first** option, with `(Recommended)` appended to its label |
| *Other (type your own)* | the runtime-appended *Other* row - never author it |
| multiple checkbox | `multiSelect: true` |
| richer context (mockup, diff, config) | `options[].preview` (markdown, single-select only) |

When the host has no UI (a non-interactive run), the tool is absent and the digest is the same batched
questions as text.

## The live-verification plan question

A grilling whose change does something on live (bot behaviour, server code, SQL, config) carries one more
question: the item's **whole live-verification plan**. Docs, skills and tooling items skip it. The drafted
plan - each step, its command, its expected output - goes in the `preview` of the options; the options are
the verdicts: `auto` (an agent verifies alone: status, observe db/console/logs, startcheck, `.wth`) and
`human` (needs the user in a client), recommended first, with *Other* for a corrected plan. The confirmed
plan is saved with `roadmap vplan set N --verdict auto|human --file F` and the decision recorded like any
other (`docs/roadmap-format.md`, `item_verify_plans`).
