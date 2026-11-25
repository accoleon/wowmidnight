"""pageload - the one Chromium page loader of the recon tools (tools/spawn-recon, tools/dungeon-recon).

A page is opened in the system Chromium (`/usr/bin/chromium`) through Playwright for Python, with a persistent
profile under `$RUNTIME_ROOT/cache/chromium-profile` (never the user's own profile), headless unless the tool
runs with `--headed`. A headed window lets the user pass a bot challenge by hand; the profile keeps the clearance
for later headless runs. Nothing hides the browser: no stealth plugin, no faked fingerprint, no user agent but
Chromium's own. A site that refuses the browser or answers with a challenge is reported (PageError), never
worked around. Page loads are at least PACE_SECONDS apart.

`load(url)` returns the rendered DOM (`page.content()`). `load(url, tabs=True)` also returns the text of every
tab pane (ARIA `role="tabpanel"`; hidden panes are read from the DOM, an empty one is clicked open), labelled
by its tab name path (`Dungeon Journal / Nalorakk / Abilities`), plus the page outside the panes under "".
`sections_html` / `split_sections` store and read that sectioned form as one HTML text, so the tools' existing
HTML caches keep it; an older cache entry (a plain page) splits to None.

Playwright is imported on the first load only: the parsing helpers and the tools' offline tests need just the
standard library. Usage from tools/<dir>/<tool>:

    sys.path.insert(0, str(ROOT / "tools" / "lib"))
    import pageload
"""

import atexit
import html as htmllib
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main_checkout():
    """The main checkout: a linked worktree lives under <main>/.claude/worktrees/."""
    parts = ROOT.parts
    if ".claude" in parts and "worktrees" in parts:
        return Path(*parts[: parts.index(".claude")])
    return ROOT


RUNTIME_ROOT = Path(os.environ.get("RUNTIME_ROOT") or main_checkout().parent / "wowmidnight-runtime")
PROFILE_DIR = RUNTIME_ROOT / "cache" / "chromium-profile"
CHROMIUM = Path("/usr/bin/chromium")
PACE_SECONDS = 1.5         # the least time between two page loads, whichever tool asks
GOTO_TIMEOUT_MS = 60000
RENDER_SECONDS = 15        # a tabbed page: the most time spent waiting for the DOM to settle
CHALLENGE_SECONDS = 300    # --headed: how long the user has to pass a challenge in the window

CHALLENGE_TITLES = ("just a moment", "attention required", "please wait", "verify you are human",
                    "checking your browser")
CHALLENGE_MARKERS = ("cf-challenge", "cf_chl_opt", "/cdn-cgi/challenge-platform", "challenges.cloudflare.com")


class PageError(Exception):
    """A page that could not be read. kind: challenge (a bot check answered), refused (an HTTP error that is not
    a 404), unreachable (network, timeout) or browser (Playwright, Chromium or the profile)."""

    def __init__(self, kind, url, detail):
        super().__init__("%s: %s" % (url, detail))
        self.kind, self.url, self.detail = kind, url, detail

    @property
    def hint(self):
        """What the user can do about it in the browser ("" when nothing)."""
        if self.kind == "challenge":
            return "run with --headed to pass it by hand (the Chromium profile keeps the clearance)"
        if self.kind == "refused":
            return "run with --headed to try a visible Chromium"
        return ""


@dataclass
class Page:
    url: str                      # the final URL after redirects
    status: int                   # the main document's HTTP status (0 when Chromium gave no response)
    title: str
    html: str                     # the rendered DOM; "" for a 404/410
    sections: list = field(default_factory=list)   # [(tab path, html)], tabs=True on a page with tab panes

    @property
    def missing(self):
        return self.status in (404, 410)


# ---------------------------------------------------------------------------
# Classification (standard library; tested offline)
# ---------------------------------------------------------------------------

def challenge_marker(status, title, html, headers=None):
    """The reason a page is a bot challenge, else None. The page markers count only on an error status or a
    short page: a normal page may embed a challenge widget script."""
    t = (title or "").strip().lower()
    for c in CHALLENGE_TITLES:
        if t.startswith(c):
            return 'title "%s"' % title.strip()
    waf = (headers or {}).get("x-amzn-waf-action", "")
    if waf in ("challenge", "captcha"):
        return "AWS WAF %s" % waf
    if status in (403, 429, 503) or len(html or "") < 20000:
        low = (html or "")[:200000].lower()
        for m in CHALLENGE_MARKERS:
            if m in low:
                return "marker %s" % m
    return None


def refusal(status, title, html, headers=None):
    """A description of an HTTP refusal (an error status that is not 404/410), else None."""
    if status < 400 or status in (404, 410):
        return None
    who = ""
    server = (headers or {}).get("server", "").lower()
    low = (html or "")[:20000].lower()
    if "cloudfront" in server or "generated by cloudfront" in low:
        who = ", CloudFront"
        m = re.search(r"(?i)request blocked", html or "")
        if m:
            who += " 'Request blocked'"
    elif "cloudflare" in server:
        who = ", Cloudflare"
    return "HTTP %d%s%s" % (status, who, (": " + title.strip()) if title and title.strip() else "")


# ---------------------------------------------------------------------------
# The sectioned form: one HTML text, a comment before each tab's pane
# ---------------------------------------------------------------------------

SECTIONS_HEAD = "<!-- pageload sections -->"
_SECTION_RX = re.compile(r"<!-- pageload-tab: (.*?) -->")


def sections_html(sections):
    """[(tab path, html)] -> one HTML text that split_sections reads back."""
    out = [SECTIONS_HEAD]
    for name, body in sections:
        out.append("<!-- pageload-tab: %s -->" % htmllib.escape(name.replace("--", "- -"), quote=False))
        out.append(body)
    return "\n".join(out) + "\n"


def split_sections(text):
    """The sectioned form -> [(tab path, html)]; None for a plain page (an older cache entry)."""
    if not text.startswith(SECTIONS_HEAD):
        return None
    parts = _SECTION_RX.split(text[len(SECTIONS_HEAD):])
    return [(htmllib.unescape(parts[i]), parts[i + 1].strip("\n")) for i in range(1, len(parts) - 1, 2)]


# ---------------------------------------------------------------------------
# The browser
# ---------------------------------------------------------------------------

# Every role="tabpanel" in document order with its tab name path and its own HTML (nested panes removed: they
# are their own sections), and the page outside the panes. A pane's tab is the element its aria-labelledby
# names, else the [role=tab] whose aria-controls / data-href points at it, else the n-th [role=tab] beside the
# pane's group. An empty pane with a tab is clicked open once (a lazy pane). User comments (Wowhead's
# #user-comments container and its panes) are left out.
COMMENTS_SELECTOR = "#user-comments, #comments"
TABS_JS = r"""
async () => {
  const skip = '""" + COMMENTS_SELECTOR + r"""';
  const panes = [...document.querySelectorAll('[role="tabpanel"]')].filter(p => !p.closest(skip));
  if (!panes.length) return null;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const text = el => (el.textContent || '').replace(/\s+/g, ' ').trim();
  const outer = el => el.parentElement ? el.parentElement.closest('[role="tabpanel"]') : null;
  const esc = s => (window.CSS && CSS.escape) ? CSS.escape(s) : s.replace(/["\\]/g, '\\$&');
  const tabOf = p => {
    const lb = p.getAttribute('aria-labelledby');
    if (lb) {
      const els = lb.split(/\s+/).map(i => document.getElementById(i)).filter(Boolean);
      if (els.length && els.map(text).join(' ')) return [els.map(text).join(' '), els[0]];
    }
    if (p.id) {
      const sels = ['[role="tab"][aria-controls="' + esc(p.id) + '"]',
                    '[role="tab"][data-href="#' + esc(p.id.replace(/^tab-/, '')) + '"]',
                    'a[href="#' + esc(p.id) + '"]'];
      for (const s of sels) {
        const t = document.querySelector(s);
        if (t && text(t)) return [text(t), t];
      }
    }
    const group = [...p.parentElement.children].filter(e => e.getAttribute('role') === 'tabpanel');
    const idx = group.indexOf(p);
    const out = outer(p);
    for (let a = p.parentElement; a && a !== document.documentElement; a = a.parentElement) {
      const tabs = [...a.querySelectorAll('[role="tab"]')].filter(t => t.closest('[role="tabpanel"]') === out
                                                                       && text(t));
      if (tabs.length) {
        if (tabs.length === group.length) return [text(tabs[idx]), tabs[idx]];
        break;
      }
    }
    return ['tab ' + (idx + 1), null];
  };
  const own = p => {
    const c = p.cloneNode(true);
    c.querySelectorAll('[role="tabpanel"], script, style, noscript').forEach(e => e.remove());
    return c;
  };
  const names = new Map();
  const tabs = new Map();
  for (const p of panes) {
    const [n, t] = tabOf(p);
    names.set(p, n);
    tabs.set(p, t);
  }
  const path = p => {
    const out = [];
    for (let q = p; q; q = outer(q)) out.unshift(names.get(q));
    return out.join(' / ');
  };
  const sections = [];
  const rest = document.body.cloneNode(true);
  rest.querySelectorAll('[role="tabpanel"], script, style, noscript, ' + skip).forEach(e => e.remove());
  sections.push(['', rest.innerHTML]);
  for (const p of panes) {
    let c = own(p);
    if (!text(c) && tabs.get(p)) {
      tabs.get(p).click();
      await sleep(800);
      c = own(p);
    }
    sections.push([path(p), c.innerHTML]);
  }
  return sections;
}
"""

_last_load = [0.0]


class Loader:
    """One Chromium (persistent profile) for the whole run, started on the first load."""

    def __init__(self, headed=False, profile=PROFILE_DIR, chromium=CHROMIUM, pace=PACE_SECONDS, log=None):
        self.headed, self.profile, self.chromium = headed, Path(profile), Path(chromium)
        self.pace = max(pace, PACE_SECONDS)
        self.log = log or (lambda msg: print(msg, file=sys.stderr))
        self._pw = self._ctx = self._page = None

    def _start(self):
        if self._page is not None:
            return self._page
        if not self.chromium.exists():
            raise PageError("browser", str(self.chromium), "no Chromium at %s" % self.chromium)
        try:
            from playwright.sync_api import Error, sync_playwright  # lazy: the offline tests never load a page
        except ImportError:
            raise PageError("browser", "playwright", "Playwright for Python is not installed: run the tool "
                            "itself (uv reads its script header), not `python3 <tool>`") from None
        self.profile.mkdir(parents=True, exist_ok=True)
        self._pw = sync_playwright().start()
        try:
            self._ctx = self._pw.chromium.launch_persistent_context(
                str(self.profile), executable_path=str(self.chromium), headless=not self.headed)
        except Error as e:
            self._pw.stop()
            self._pw = None
            msg = str(e).splitlines()[0] if str(e) else type(e).__name__
            if re.search(r"(?i)singleton|profile.*in use|lock", str(e)):
                msg = "the profile %s is in use by another Chromium (one run at a time)" % self.profile
            raise PageError("browser", str(self.chromium), "Chromium did not start: %s" % msg) from None
        atexit.register(self.close)
        self._page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        return self._page

    def close(self):
        try:
            if self._ctx is not None:
                self._ctx.close()
            if self._pw is not None:
                self._pw.stop()
        except Exception:  # noqa: BLE001 - closing at exit never masks the run's own result
            pass
        self._pw = self._ctx = self._page = None

    def _settle(self, page, seconds):
        """Wait for the load event, network quiet and a DOM whose text length stops changing."""
        from playwright.sync_api import Error

        end = time.monotonic() + seconds
        for state, ms in (("load", 20000), ("networkidle", 8000)):
            try:
                page.wait_for_load_state(state, timeout=max(1, int(min(ms, (end - time.monotonic()) * 1000))))
            except Error:
                pass
        last, same = -1, 0
        while time.monotonic() < end and same < 2:
            try:
                n = page.evaluate("() => document.body ? document.body.innerText.length : 0")
            except Error:
                n = -2
            same = same + 1 if n == last else 0
            last = n
            time.sleep(0.5)

    def _challenge_cleared(self, page, url, why):
        """--headed: wait for the user to pass the challenge in the window."""
        self.log("pageload: %s answered with a bot challenge (%s); pass it in the Chromium window "
                 "(waiting up to %d s)" % (url, why, CHALLENGE_SECONDS))
        end = time.monotonic() + CHALLENGE_SECONDS
        while time.monotonic() < end:
            time.sleep(1.0)
            try:
                if challenge_marker(200, page.title(), page.content()) is None:
                    return True
            except Exception:  # noqa: BLE001 - the page navigates while the challenge resolves
                continue
        return False

    def load(self, url, tabs=False):
        """The page at url, PACE_SECONDS after the previous load. A 404/410 is a Page with html "";
        a challenge or another HTTP error raises PageError."""
        page = self._start()
        from playwright.sync_api import Error

        wait = _last_load[0] + self.pace - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_load[0] = time.monotonic()
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT_MS)
        except Error as e:
            first = str(e).splitlines()[0] if str(e) else type(e).__name__
            raise PageError("unreachable", url, first) from None
        status = resp.status if resp is not None else 0
        headers = {k.lower(): v for k, v in (resp.headers if resp is not None else {}).items()}
        title, html = page.title(), page.content()
        why = challenge_marker(status, title, html, headers)
        if why:
            if not (self.headed and self._challenge_cleared(page, url, why)):
                raise PageError("challenge", url, "a bot challenge to the %s browser (%s)"
                                % ("headed" if self.headed else "headless", why))
            self._settle(page, RENDER_SECONDS)
            resp, status, headers = None, 200, {}
            title, html = page.title(), page.content()
        if status in (404, 410):
            return Page(page.url, status, title, "")
        bad = refusal(status, title, html, headers)
        if bad:
            raise PageError("refused", url, "refused the %s browser (%s)"
                            % ("headed" if self.headed else "headless", bad))
        if not tabs:
            return Page(page.url, status, title, html)
        self._settle(page, RENDER_SECONDS)
        sections = page.evaluate(TABS_JS) or []
        return Page(page.url, status, page.title(), page.content(), [(n, h) for n, h in sections])


_shared = {}


def shared(headed=False):
    """The run's one Loader; the first caller's headed setting wins for the run."""
    if "loader" not in _shared:
        _shared["loader"] = Loader(headed=headed)
    return _shared["loader"]
