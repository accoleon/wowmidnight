"""The one parser of a live-verification plan's steps: `roadmap vplan check` validates a plan with it and the
queue drainer (tools/queue/drain verify) runs the plan with it, so a plan that passes the check runs as written."""
from __future__ import annotations

import re

STEP_RE = re.compile(r"(?m)^\s*(\d+)[.)]\s+")   # a numbered step: `1. ` or `1) ` at line start
EXPECTED_RE = re.compile(r"expected[:,\s]", re.I)


def plan_steps(body):
    """[(n, text)]: the numbered steps; prose before step 1 is not a step and is never run or judged."""
    parts = STEP_RE.split(body)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def first_command(text):
    """The first fenced block's body, else the first backticked span; None without either."""
    fence = re.search(r"```[^\n]*\n(.*?)```", text, re.S)
    return fence.group(1).strip() if fence else (re.search(r"`([^`\n]+)`", text) or [None, None])[1]


def split_step(text):
    """(command, expected): the step's first command before its "expected", and the text the output is judged
    against ("" without one; the check refuses that step). A step that writes "Expected ..." before its command
    runs that command and is judged against the whole step."""
    m = EXPECTED_RE.search(text)
    head, exp = (text[:m.start()], text[m.end():]) if m else (text, "")
    cmd = first_command(head)
    if not cmd and m:
        cmd, exp = first_command(text), text
    return cmd, exp.strip()


def step_errors(body):
    """Per-step findings of an auto plan: no numbered step, or a step without its own command or its own
    expected text (the drainer judges each step's output against that step's expected text alone)."""
    steps = plan_steps(body)
    if not steps:
        return ["an auto plan has no numbered steps (`1. ` at line start - the drainer runs each step's first "
                "command, so a bullet list runs its first backticked word)"]
    errors = []
    no_cmd, no_exp = [], []
    for n, text in steps:
        cmd, exp = split_step(text)
        if not cmd:
            no_cmd.append(str(n))
        if not exp:
            no_exp.append(str(n))
    if no_cmd:
        errors.append(f"auto plan step(s) {', '.join(no_cmd)} have no command (a fenced block or a `backticked` "
                      "span) - the live watch is not a step: drain runs it before the plan")
    if no_exp:
        errors.append(f"auto plan step(s) {', '.join(no_exp)} have no expected text of their own (`Expected: ...` "
                      "in the step)")
    return errors
