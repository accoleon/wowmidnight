"""Which billing a headless or interactive Claude session uses: the plan quota or the API credit.

One resolution for research, bot-watch, the queue drainer's judge and `usage session`. Order: an explicit
flag, then $WOW_CLAUDE_BILLING, then the tool's entry in the `billing` map of $RUNTIME_ROOT/usage/api-credit.json
(carried in `usage pace --json` as `billing_config`), then `billing_choice` of the same document. A value of
`auto` (or none) falls through to the next source. Stdlib only.
"""
import json
import os
import subprocess
from collections import namedtuple

BILLING_ENV = "WOW_CLAUDE_BILLING"
VALUES = ("api", "plan")
Choice = namedtuple("Choice", "billing reason doc")   # doc: the `usage pace --json` dict, None when never read


def _norm(value):
    value = (value or "").strip().lower()
    return value if value in VALUES else None


def pace_doc(usage_argv, timeout=30):
    """`usage pace --json` as a dict; None when the command fails or prints no JSON object."""
    try:
        p = subprocess.run(list(usage_argv) + ["pace", "--json"], capture_output=True, text=True, timeout=timeout)
        doc = json.loads(p.stdout) if p.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return doc if isinstance(doc, dict) else None


def resolve(tool, flag=None, usage_argv=None, env=None, doc=None):
    """-> Choice(billing "api"|"plan", reason, doc). `doc` (or `usage_argv`, run lazily) supplies the pace
    document only when no flag or variable decides; an unreadable pace is plan."""
    env = os.environ if env is None else env
    if _norm(flag):
        return Choice(_norm(flag), "explicit flag", None)
    if _norm(env.get(BILLING_ENV)):
        return Choice(_norm(env.get(BILLING_ENV)), f"${BILLING_ENV}", None)
    if doc is None and usage_argv is not None:
        doc = pace_doc(usage_argv)
    if doc is None:
        return Choice("plan", "the pace cannot be read", None)
    cfg = doc.get("billing_config")
    configured = _norm(cfg.get(tool)) if isinstance(cfg, dict) else None
    if configured:
        return Choice(configured, f"the config's billing.{tool}", doc)
    choice = _norm(doc.get("billing_choice"))
    if choice is None:
        return Choice("plan", "the pace has no billing_choice", doc)
    return Choice(choice, doc.get("billing_reason") or "billing_choice", doc)
